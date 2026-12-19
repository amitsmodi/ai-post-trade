trades = {
    "FX12345": {
        "trade_id": "FX12345",
        "product": "FX Forward",
        "status": "LIVE",
        "value_date": "2026-09-05"
    }
}

events = {
    "FX12345": [
        {
            "event_type": "NEW",
            "event_status": "PROCESSED"
        }
    ]
}

cashflows = {
    "FX12345": [
        {
            "cashflow_id": "CF001",
            "currency": "USD",
            "amount": 1000000,
            "value_date": "2026-09-05",
            "status": "ELIGIBLE"
        },
        {
            "cashflow_id": "CF002",
            "currency": "EUR",
            "amount": -850000,
            "value_date": "2026-09-05",
            "status": "ELIGIBLE"
        }
    ]
}

settlements = {
    "FX12345": [
        {
            "settlement_id": "ST001",
            "cashflow_id": "CF001",
            "processing_state": "EXCEPTION",
            "exception_reason": "VALUE_DATE_NOT_BUSINESS_DAY"
        },
        {
            "settlement_id": "ST002",
            "cashflow_id": "CF002",
            "processing_state": "EXCEPTION",
            "exception_reason": "VALUE_DATE_NOT_BUSINESS_DAY"
        }
    ]
}

ui_settlement_data = {
    "FX12345": {
        "state": "RISK_CHECK_FAILED"
    }
}

replays = {
    "FX12345": [
        {
            "attempt": 1,
            "result": "FAILED",
            "reason": "Settlement processing failed"
        }
    ],
    "FX99999": [
        {
            "attempt": 1,
            "result": "REJECTED",
            "reason": "Missing mandatory counterparty data"
        }
    ]
}
