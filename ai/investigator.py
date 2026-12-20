import json
import asyncio
from typing import Any
from openai import OpenAI
from mcp import Client
from ai.schemas import (
    InvestigationNarrative,
    InvestigationResult,
    SettlementStatus,
    UIConsistency,
)
from rules.settlement_rules import compare_ui_settlement_state
from ai.prompts import SYSTEM_INSTRUCTIONS
from ai.schemas import INVESTIGATION_SCHEMA, TOOLS
from rules.settlement_rules import check_settlement_state
from rules.investigation_policy import get_tools_for_stage
from tools.replay_tools import get_replay
from tools.tool_executor import execute_tool_call
from rules.lifecycle_rules import count_financial_settlements
from tools.trade_tools import (
    calculate_settlement_status,
    get_cashflows,
    get_events,
    get_settlement,
    get_trade,
    get_ui_settlement_state,
)


NARRATIVE_INSTRUCTIONS = """
You are the narrative component of a post-trade investigator.
Explain only the evidence supplied by the application.
Do not request or call tools.
Do not calculate money amounts, settlement counts, or lifecycle classifications;
those are calculated deterministically by Python.
Do not invent missing facts. Separate confirmed evidence from possibilities.
Explain synthetic cancellation records as aggregate control records, not
additional financial obligations.
"""

TOOL_REGISTRY = {
    "get_trade": get_trade,
    "get_events": get_events,
    "get_cashflows": get_cashflows,
    "get_settlement": get_settlement,
    "get_replay": get_replay,
    "get_ui_settlement_state": get_ui_settlement_state,
    "check_settlement_state": check_settlement_state,
}


def _get_tool_result_list(
    tool_evidence: dict[str, Any],
    tool_name: str,
    result_key: str
) -> list[Any]:
    result = tool_evidence.get(tool_name)
    if result is None:
        return []
    if not isinstance(result, dict):
        raise TypeError(f"{tool_name} result must be an object")

    values = result.get(result_key)
    if not isinstance(values, list):
        raise TypeError(
            f"{tool_name} result must contain a list in '{result_key}'"
        )

    return values


def assemble_investigation_result(
    trade_id: str,
    tool_evidence: dict[str, Any],
    narrative: InvestigationNarrative,
) -> InvestigationResult:

    # 1. Extract trade facts
    trade_result = tool_evidence.get("get_trade_tool") or {}
    trade = trade_result.get("trade") or {}
    trade_status = trade.get("status", "UNKNOWN")

    # 2. Extract lifecycle events
    lifecycle_result = tool_evidence.get("get_lifecycle_investigation_tool") or {}
    events = _get_tool_result_list(
        tool_evidence, "get_events_tool", "events"
    ) or lifecycle_result.get("lifecycle_events", [])

    event_statuses = [
        event.get("event_status", "UNKNOWN")
        for event in events
        if isinstance(event, dict)
    ]

    # 3. Extract cashflows
    cashflows = _get_tool_result_list(
        tool_evidence, "get_cashflows_tool", "cashflows"
    ) or lifecycle_result.get("cashflows", [])
    cashflow_count = len(cashflows)

    # 4. Extract settlements
    settlement_groups = _get_tool_result_list(
        tool_evidence, "get_settlement_tool", "settlements"
    )

    settlement_records = [
        settlement
        for group in settlement_groups
        if isinstance(group, dict)
        for settlement in group.get("settlements", [])
        if isinstance(settlement, dict)
        and settlement.get("isSynthetic") is not True
    ]

    # Synthetic settlements are aggregate/control records, never extra
    # financial obligations. The transaction settlement tool also excludes
    # them, but retain this defensive filter at the result boundary.
    if not settlement_records:
        settlement_records = [
            item for item in lifecycle_result.get("financial_settlements", [])
            if isinstance(item, dict) and item.get("isSynthetic") is not True
        ]
    settlement_count = count_financial_settlements(settlement_records)

    lifecycle_events = lifecycle_result.get("lifecycle_events") or events
    amendment_analyses = lifecycle_result.get("amendment_analyses") or []
    synthetic_cancellation = lifecycle_result.get("synthetic_cancellation")
    cancellation_analysis = lifecycle_result.get("cancellation_analysis")

    processing_states = [
        settlement.get("processing_state", "UNKNOWN")
        for settlement in settlement_records
    ]

    unique_states = set(processing_states)

    # 5. Calculate UI consistency
    ui_result = tool_evidence.get(
        "get_ui_settlement_state_tool"
    ) or {}

    ui_settlement = ui_result.get("ui_settlement") or {}
    ui_state = ui_settlement.get("state")

    if not trade_result.get("found", False):
        # Trade does not exist: UI check is not applicable.
        ui_state = "NOT_CHECKED"
        ui_consistent = UIConsistency.NOT_APPLICABLE

    elif not ui_state or ui_state == "NOT_FOUND":
        # Trade exists, but no UI read-model record is available.
        ui_state = "NOT_CHECKED"
        ui_consistent = UIConsistency.NOT_CHECKED

    elif len(unique_states) == 1 and "UNKNOWN" not in unique_states:
        # Compare authoritative transaction state with UI state.
        comparison = compare_ui_settlement_state(
            next(iter(unique_states)),
            ui_state
        )
        ui_consistent = UIConsistency(
            comparison["ui_consistent"]
        )

    else:
        # No single reliable transaction state to compare.
        ui_consistent = UIConsistency.NOT_CHECKED

    # 6. Settlement status — conservative interim rule
    settled_states = {"SETTLED"}

    if processing_states and all(
        state in settled_states for state in processing_states
    ):
        settlement_status = SettlementStatus.COMPLETELY_SETTLED

    elif any(
        state in settled_states for state in processing_states
    ):
        settlement_status = SettlementStatus.PARTIALLY_SETTLED

    else:
        settlement_status = SettlementStatus.NOT_SETTLED

    # 7. Assemble final result
    return InvestigationResult(
        trade_id=trade_id,
        cashflow_count=cashflow_count,
        settlement_count=settlement_count,
        settlement_status=settlement_status,
        trade_status=trade_status,
        event_statuses=event_statuses,
        processing_states=processing_states,
        likely_root_cause=narrative.likely_root_cause,
        description=narrative.description,
        evidence=narrative.evidence,
        recommended_action=narrative.recommended_action,
        ui_state=ui_state,
        ui_consistent=ui_consistent,
        lifecycle_events=lifecycle_events,
        amendment_analyses=amendment_analyses,
        financial_settlements=settlement_records,
        synthetic_cancellation=synthetic_cancellation,
        cancellation_analysis=cancellation_analysis,
    )

def investigate(trade_id="FX99999", max_tool_calls=10, client=None):
    client = client or OpenAI()
    input_items = [{"role": "user", "content": f"Why has {trade_id} not settled?"}]
    tool_call_count = 0
    response = None

    while True:
        if tool_call_count >= max_tool_calls:
            print("Investigation stopped: maximum tool calls reached.")
            break

        response = client.responses.create(
            model="gpt-5.6",
            instructions=SYSTEM_INSTRUCTIONS,
            input=input_items,
            tools=TOOLS,
            text={
                "format": {
                    "type": "json_schema",
                    "name": "investigation_result",
                    "strict": True,
                    "schema": INVESTIGATION_SCHEMA
                }
            }
        )

        input_items.extend(response.output)
        tool_outputs = []

        for item in response.output:
            if item.type != "function_call":
                continue

            tool_call_count += 1
            arguments = json.loads(item.arguments)
            tool = TOOL_REGISTRY.get(item.name)
            result = {"error": "Unknown tool"} if tool is None else tool(**arguments)

            if item.name == "get_settlement" and tool is not None:
                settlement_status = calculate_settlement_status(
                    cashflows=get_cashflows(arguments["trade_id"]),
                    settlements=get_settlement(arguments["trade_id"])
                )
                print("Calculated settlement status:", settlement_status)

            print("\nTool:", item.name)
            print("Result:", result)
            tool_outputs.append({
                "type": "function_call_output",
                "call_id": item.call_id,
                "output": json.dumps(result)
            })

        if not tool_outputs:
            break
        input_items.extend(tool_outputs)

    return response.output_text if response is not None else None


async def investigate_with_mcp(
    client: Client,
    openai_client: OpenAI,
    openai_tools: list[dict[str, Any]],
    investigation_stage: str,
    trade_id: str,
    trade_output: str
) -> InvestigationResult:
    instructions = """
    You are a post-trade investigation assistant.

    The application has already performed the initial trade lookup.

    Investigation rules:
    1. Use the supplied trade lookup evidence.
    2. If the trade does not exist, investigate replay only.
    3. If the trade exists, investigate downstream records.
    4. Use RAG only when internal procedure guidance is needed.
    5. Call search_settlement_procedures_tool at most once.
    6. Never invent facts. Distinguish observed facts from assumptions.
    7. Report transaction-side settlement states and UI read-model states separately.
    """
    stage_tools = get_tools_for_stage(openai_tools, investigation_stage)
    rag_call_count = {"count": 0}
    rag_lock = asyncio.Lock()

    tool_evidence = {
        "get_trade_tool": json.loads(trade_output)
    }

    # Lifecycle collection is application-controlled, not left to an LLM
    # tool-choice decision. Trade-not-found investigations remain replay-only.
    if investigation_stage == "TRADE_FOUND":
        lifecycle_response = await client.call_tool(
            "get_lifecycle_investigation_tool",
            {"trade_id": trade_id},
        )
        if lifecycle_response.is_error:
            raise RuntimeError("Lifecycle investigation lookup failed")

        lifecycle_data = None
        for content in lifecycle_response.content:
            if hasattr(content, "text"):
                lifecycle_data = json.loads(content.text)
                break

        if not isinstance(lifecycle_data, dict):
            raise RuntimeError("Lifecycle investigation returned no JSON object")

        tool_evidence["get_lifecycle_investigation_tool"] = lifecycle_data

    user_question = (
        f"Investigate trade {trade_id} and explain its post-trade lifecycle.\\n\\n"
        f"Initial trade lookup evidence:\\n{trade_output}\\n\\n"
        f"Deterministic lifecycle evidence:\\n"
        f"{json.dumps(tool_evidence.get('get_lifecycle_investigation_tool', {}))}"
    )

    response = openai_client.responses.create(
        model="gpt-5.6",
        instructions=instructions,
        input=user_question,
        tools=stage_tools,
    )

    while True:
        function_calls = [
            item for item in response.output if item.type == "function_call"
        ]
        if not function_calls:
            response = openai_client.responses.parse(
                model="gpt-5.6",
                instructions=NARRATIVE_INSTRUCTIONS,
                input=[
                    {
                        "role": "user",
                        "content": (
                            f"Investigate trade {trade_id}.\\n"
                            f"Evidence collected: {json.dumps(tool_evidence)}\\n"
                            "Produce only the investigation narrative. "
                            "Do not calculate or reproduce factual summary fields."
                        )
                    }
                ],
                text_format=InvestigationNarrative
            )
            break

        tool_results = await asyncio.gather(
            *[
                execute_tool_call(
                    client,
                    item,
                    investigation_stage,
                    rag_call_count,
                    rag_lock
                )
                for item in function_calls
            ]
        )

        # Collect outputs for OpenAI.
        tool_outputs = [
            result["function_call_output"]
            for result in tool_results
        ]

        # Preserve evidence for Python.
        for result in tool_results:
            if result["tool_data"] is not None:
                tool_evidence[result["tool_name"]] = result["tool_data"]


        cashflows = _get_tool_result_list(
            tool_evidence,
            "get_cashflows_tool",
            "cashflows"
        )
        settlements_by_cashflow = _get_tool_result_list(
            tool_evidence,
            "get_settlement_tool",
            "settlements"
        )

        cashflow_count = len(cashflows)

        settlement_count = 0
        for cashflow in settlements_by_cashflow:
            if not isinstance(cashflow, dict):
                raise TypeError("Settlement result entries must be objects")
            cashflow_settlements = cashflow.get("settlements", [])
            if not isinstance(cashflow_settlements, list):
                raise TypeError("Cashflow settlements must be a list")
            settlement_count += len(cashflow_settlements)

        print("Calculated cashflow count:", cashflow_count)
        print("Calculated settlement count:", settlement_count)

        settlements = _get_tool_result_list(
            tool_evidence,
            "get_settlement_tool",
            "settlements"
        )

        print("DEBUG settlement evidence:", json.dumps(
            tool_evidence.get("get_settlement_tool"), indent=2
        ))

        print("DEBUG UI evidence:", json.dumps(
            tool_evidence.get("get_ui_settlement_state_tool"), indent=2
        ))

        # Extract the UI settlement state from the tool evidence.
        ui_result = tool_evidence.get("get_ui_settlement_state_tool")

        print("DEBUG settlement evidence:", json.dumps(
            tool_evidence.get("get_settlement_tool"), indent=2
        ))

        print("DEBUG UI evidence:", json.dumps(
            tool_evidence.get("get_ui_settlement_state_tool"), indent=2
        ))

        # Extract transaction-side settlement states.
        transaction_states = [
            settlement.get("processing_state")
            for cashflow in settlements
            for settlement in cashflow.get("settlements", [])
            if settlement.get("processing_state")
        ]

        # Extract the UI state.
        ui_state = None

        if isinstance(ui_result, dict):
            ui_state = (
                ui_result
                .get("ui_settlement", {})
                .get("state")
            )

        # Compare only when there is one state and an actual UI record.
        if len(set(transaction_states)) == 1 and ui_state and ui_state != "NOT_FOUND":
            ui_comparison = compare_ui_settlement_state(
                transaction_states[0],
                ui_state
            )
        else:
            ui_comparison = {
                "ui_consistent": "NOT_CHECKED",
                "reason": "Transaction states are missing or contain multiple values."
            }

        print("Python-calculated UI consistency:", ui_comparison)

        response = openai_client.responses.parse(
            model="gpt-5.6",
            instructions=NARRATIVE_INSTRUCTIONS,
            input=[
                {
                    "role": "user",
                    "content": (
                        f"Investigate trade {trade_id}.\n"
                        f"Evidence collected: {json.dumps(tool_evidence)}\n"
                        "Produce only the investigation narrative. "
                        "Do not calculate or reproduce factual summary fields."
                    )
                }
            ],
            text_format=InvestigationNarrative
        )
        break

    narrative = response.output_parsed

    result = assemble_investigation_result(
        trade_id=trade_id,
        tool_evidence=tool_evidence,
        narrative=narrative,
    )

    print("\nFinal Investigation Result:")
    print(result.model_dump_json(indent=2))

    return result
