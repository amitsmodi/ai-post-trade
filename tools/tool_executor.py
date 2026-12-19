import asyncio
import json
from typing import Any

from mcp import Client

from rules.investigation_policy import is_tool_allowed


async def execute_tool_call(
    client: Client,
    item: Any,
    investigation_stage: str,
    rag_call_count: dict[str, int],
    rag_lock: asyncio.Lock
) -> dict[str, Any]:

    print(f"Tool selected: {item.name}")
    print(f"Arguments: {item.arguments}")

    if not is_tool_allowed(item.name, investigation_stage):
        print(f"BLOCKED by policy: {item.name}")

        return {
            "function_call_output": {
                "type": "function_call_output",
                "call_id": item.call_id,
                "output": json.dumps({
                    "success": False,
                    "error": "TOOL_BLOCKED_BY_POLICY",
                    "message": (
                        f"Tool {item.name} is not permitted "
                        f"during stage {investigation_stage}."
                    )
                })
            },
            "tool_name": item.name,
            "tool_data": None
        }

    if item.name == "search_settlement_procedures_tool":
        async with rag_lock:
            print(f"RAG call count: {rag_call_count['count']}")

            if rag_call_count["count"] >= 1:
                return {
                    "function_call_output": {
                        "type": "function_call_output",
                        "call_id": item.call_id,
                        "output": json.dumps({
                            "success": False,
                            "error": "RAG_CALL_LIMIT_REACHED",
                            "message": "Procedure search has already been performed."
                        })
                    },
                    "tool_name": item.name,
                    "tool_data": None
                }

            rag_call_count["count"] += 1
            print(f"RAG call count incremented: {rag_call_count['count']}")

    arguments = json.loads(item.arguments)
    result = await client.call_tool(item.name, arguments)

    content_data = [
        content.model_dump()
        for content in result.content
    ]

    # Preserve the original tool data for Python calculations.
    tool_data = None

    for content in result.content:
        if hasattr(content, "text"):
            try:
                tool_data = json.loads(content.text)
            except (json.JSONDecodeError, TypeError):
                tool_data = content.text
            break

    return {
        "function_call_output": {
            "type": "function_call_output",
            "call_id": item.call_id,
            "output": json.dumps(content_data)
        },
        "tool_name": item.name,
        "tool_data": tool_data
    }