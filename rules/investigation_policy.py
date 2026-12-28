import json


TOOL_POLICIES = {
    "TRADE_NOT_FOUND": {
        "allowed_tools": {
            "get_replay_tool"
        }
    },
    "TRADE_FOUND": {
        "allowed_tools": {
            "get_events_tool",
            "get_cashflows_tool",
            "get_settlement_tool",
            "get_ui_settlement_state_tool",
            "search_settlement_procedures_tool",
            "get_replay_tool",
            "get_netting_cashflows_tool",
            "check_missing_ndf_fixing_break_tool"
        }
    }
}


def determine_investigation_stage(tool_name: str, tool_output: str) -> str | None:
    if tool_name != "get_trade_tool":
        return None

    result = json.loads(tool_output)
    if result.get("found") is True:
        return "TRADE_FOUND"

    return "TRADE_NOT_FOUND"


def is_tool_allowed(tool_name: str, investigation_stage: str) -> bool:
    if investigation_stage == "INITIAL":
        return tool_name == "get_trade_tool"

    policy = TOOL_POLICIES.get(investigation_stage)
    if not policy:
        return False

    return tool_name in policy["allowed_tools"]


def get_tools_for_stage(
    openai_tools: list[dict],
    investigation_stage: str
) -> list[dict]:
    allowed_tools = TOOL_POLICIES[investigation_stage]["allowed_tools"]

    return [
        tool for tool in openai_tools
        if tool["name"] in allowed_tools
    ]
