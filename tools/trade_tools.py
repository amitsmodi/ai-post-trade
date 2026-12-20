from data.mock_data import (
    cashflows,
    events,
    settlements,
    trades,
    ui_settlement_data,
)
from data.lifecycle_mock_data import LIFECYCLE_CASES


def _lifecycle_case(trade_id):
    return LIFECYCLE_CASES.get(trade_id)


def get_trade(trade_id):
    trade = trades.get(trade_id)
    if trade is not None:
        return trade
    case = _lifecycle_case(trade_id)
    return case.get("trade") if case else None


def get_events(trade_id):
    if trade_id in events:
        return events[trade_id]
    case = _lifecycle_case(trade_id)
    return case.get("events", []) if case else []


def get_cashflows(trade_id):
    if trade_id in cashflows:
        return cashflows[trade_id]
    case = _lifecycle_case(trade_id)
    return case.get("cashflows", []) if case else []


def get_settlement(trade_id):
    trade_cashflows = get_cashflows(trade_id)
    if trade_id in settlements:
        trade_settlements = settlements[trade_id]
    else:
        case = _lifecycle_case(trade_id)
        trade_settlements = case.get("settlements", []) if case else []

    result = []

    for cashflow in trade_cashflows:
        cashflow_id = cashflow["cashflow_id"]

        related_settlements = [
            settlement
            for settlement in trade_settlements
            if settlement.get("cashflow_id") == cashflow_id
            and settlement.get("isSynthetic") is not True
        ]

        result.append({
            "cashflow_id": cashflow_id,
            "currency": cashflow.get("currency"),
            "amount": cashflow.get("amount"),
            "settlements": related_settlements
        })

    return result


def get_ui_settlement_state(trade_id):
    return ui_settlement_data.get(trade_id, {"state": "NOT_FOUND"})


def calculate_settlement_status(cashflows, settlements):
    settled_cashflows = {
        settlement["cashflow_id"]
        for settlement in settlements
        if settlement["processing_state"] == "SETTLED"
    }

    total_cashflows = len(cashflows)
    settled_count = len(settled_cashflows)

    if settled_count == 0:
        return "NOT_SETTLED"
    if settled_count == total_cashflows:
        return "COMPLETELY_SETTLED"
    return "PARTIALLY_SETTLED"
