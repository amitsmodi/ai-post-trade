from data.mock_data import (
    cashflows,
    events,
    settlements,
    trades,
    ui_settlement_data,
)


def get_trade(trade_id):
    return trades.get(trade_id)


def get_events(trade_id):
    return events.get(trade_id, [])


def get_cashflows(trade_id):
    return cashflows.get(trade_id, [])



def get_settlement(trade_id):
    trade_cashflows = get_cashflows(trade_id)
    trade_settlements = settlements.get(trade_id, [])

    result = []

    for cashflow in trade_cashflows:
        cashflow_id = cashflow["cashflow_id"]

        related_settlements = [
            settlement
            for settlement in trade_settlements
            if settlement["cashflow_id"] == cashflow_id
        ]

        result.append({
            "cashflow_id": cashflow_id,
            "currency": cashflow["currency"],
            "amount": cashflow["amount"],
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
