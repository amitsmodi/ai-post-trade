import os

from dotenv import load_dotenv
from mcp import Client, StdioServerParameters
from openai import OpenAI

from ai.investigator import investigate_with_mcp
from rules.investigation_policy import determine_investigation_stage
from tools.openai_tool_adapter import convert_mcp_tool_to_openai


async def main() -> None:
    load_dotenv()
    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError(
            "OPENAI_API_KEY is not set. Add it to the project .env file "
            "or set it in your environment before running mcp_client.py."
        )

    print("Jai Baberi")
    server_params = StdioServerParameters(
        command="py",
        args=["mcp_server.py"]
    )

    async with Client(server_params) as client:
        print("Connected to MCP server")

        tools = await client.list_tools()
        openai_tools = [
            convert_mcp_tool_to_openai(tool)
            for tool in tools.tools
        ]
        openai_client = OpenAI()
        trade_id = "FX99999"  # Replace with the actual trade ID you want to investigate

        print(f"Executing mandatory trade lookup: {trade_id}")
        trade_result = await client.call_tool(
            "get_trade_tool",
            {"trade_id": trade_id}
        )

        if trade_result.is_error:
            raise RuntimeError("Trade lookup failed")

        trade_output = "\n".join(
            content.text
            for content in trade_result.content
            if hasattr(content, "text")
        )

        print("\nTrade lookup result:")
        print(trade_output)

        investigation_stage = determine_investigation_stage(
            "get_trade_tool",
            trade_output
        )
        if investigation_stage is None:
            raise RuntimeError("Unable to determine the investigation stage")

        print(f"\nInvestigation stage: {investigation_stage}")

        investigation_response = await investigate_with_mcp(
            client=client,
            openai_client=openai_client,
            openai_tools=openai_tools,
            investigation_stage=investigation_stage,
            trade_id=trade_id,
            trade_output=trade_output,
        )

        print("\nInvestigation response:")
        print(investigation_response)


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
