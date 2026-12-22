from enum import Enum
from typing import Any
from pydantic import BaseModel


class SettlementStatus(str, Enum):
    COMPLETELY_SETTLED = "COMPLETELY_SETTLED"
    PARTIALLY_SETTLED = "PARTIALLY_SETTLED"
    NOT_SETTLED = "NOT_SETTLED"


class UIConsistency(str, Enum):
    CONSISTENT = "CONSISTENT"
    INCONSISTENT = "INCONSISTENT"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    NOT_CHECKED = "NOT_CHECKED"


class InvestigationResult(BaseModel):
    trade_id: str
    cashflow_count: int
    settlement_count: int
    settlement_status: SettlementStatus
    trade_status: str
    event_statuses: list[str]
    processing_states: list[str]
    likely_root_cause: str
    description: str
    evidence: list[str]
    recommended_action: str
    ui_state: str
    ui_consistent: UIConsistency
    lifecycle_events: list[dict[str, Any]]
    amendment_analyses: list[dict[str, Any]]
    financial_settlements: list[dict[str, Any]]
    synthetic_cancellation: dict[str, Any] | None
    cancellation_analysis: dict[str, Any] | None


class InvestigationNarrative(BaseModel):
    likely_root_cause: str
    description: str
    evidence: list[str]
    recommended_action: str

def trade_tool_schema(name, description):
    return {
        "type": "function",
        "name": name,
        "description": description,
        "parameters": {
            "type": "object",
            "properties": {
                "trade_id": {
                    "type": "string",
                    "description": "The trade ID"
                }
            },
            "required": ["trade_id"],
            "additionalProperties": False
        },
        "strict": True
    }


TOOLS = [
    trade_tool_schema("get_trade", "Get trade details"),
    trade_tool_schema("get_events", "Get lifecycle events for a trade"),
    trade_tool_schema("get_cashflows", "Get cashflows for a trade"),
    trade_tool_schema("get_settlement", "Get settlement details for a trade"),
    trade_tool_schema("get_replay", "Get replay attempts for a trade"),
    trade_tool_schema("get_ui_settlement_state", "Get UI settlement state for a trade"),
    {
        "type": "function",
        "name": "check_settlement_state",
        "description": "Evaluate a settlement processing state using deterministic post-trade rules.",
        "parameters": {
            "type": "object",
            "properties": {
                "state": {"type": "string", "description": "Settlement processing state"},
                "execution_time": {
                    "type": ["string", "null"],
                    "description": "Settlement execution time in ISO 8601 format"
                },
                "current_time": {
                    "type": ["string", "null"],
                    "description": "Current time in ISO 8601 format"
                }
            },
            "required": ["state", "execution_time", "current_time"],
            "additionalProperties": False
        },
        "strict": True
    }
]


INVESTIGATION_SCHEMA = {
    "type": "object",
    "properties": {
        "trade_id": {"type": "string"},
        "cashflow_count": {"type": "integer"},
        "settlement_count": {"type": "integer"},
        "settlement_status": {
            "type": "string",
            "enum": ["COMPLETELY_SETTLED", "PARTIALLY_SETTLED", "NOT_SETTLED"]
        },
        "processing_states": {"type": "array", "items": {"type": "string"}},
        "likely_root_cause": {"type": "string"},
        "description": {"type": "string"},
        "evidence": {"type": "array", "items": {"type": "string"}},
        "recommended_action": {"type": "string"},
        "ui_state": {"type": "string"},
        "ui_consistent": {
            "type": "string",
            "enum": ["CONSISTENT", "INCONSISTENT", "NOT_APPLICABLE", "NOT_CHECKED"]
        }
    },
    "required": [
        "trade_id", "cashflow_count", "settlement_count", "settlement_status",
        "processing_states", "likely_root_cause", "description", "evidence",
        "recommended_action", "ui_state", "ui_consistent"
    ],
    "additionalProperties": False
}
