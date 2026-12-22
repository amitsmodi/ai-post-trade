"""
Deterministic mock data for NEW -> AMEND -> CANCEL investigation scenarios.

Amounts are stored as decimal strings to avoid binary floating-point ambiguity.
Synthetic cancellation records are control/aggregate records and are not financial
settlements. Their amount is the total amount represented by the cancellation.
"""

LIFECYCLE_CASES = {
    # An amendment after settlement creates a delta settlement. A cancellation
    # then creates one synthetic cancellation for both financial settlements.
    "FXLIFE001": {
        "trade": {
            "trade_id": "FXLIFE001",
            "product": "FX Forward",
            "status": "CANCELLED",
            "value_date": "2026-10-15",
        },
        "events": [
            {
                "event_id": "EV001",
                "event_type": "NEW",
                "event_status": "PROCESSED",
                "amount": "100.00",
            },
            {
                "event_id": "EV002",
                "event_type": "AMEND",
                "event_status": "PROCESSED",
                "original_amount": "100.00",
                "amended_amount": "120.00",
                "settlement_state_at_amendment": "SETTLED",
            },
            {
                "event_id": "EV003",
                "event_type": "CANCEL",
                "event_status": "PROCESSED",
            },
        ],
        "cashflows": [
            {
                "cashflow_id": "CF001",
                "source_event_id": "EV001",
                "currency": "USD",
                "amount": "100.00",
                "lifecycle_status": "DELETED",
            },
            {
                "cashflow_id": "CF002",
                "source_event_id": "EV002",
                "currency": "USD",
                "amount": "20.00",
                "lifecycle_status": "DELETED",
            },
        ],
        "settlements": [
            {
                "settlement_id": "ST001",
                "cashflow_id": "CF001",
                "amount": "100.00",
                "processing_state": "CANCELLED",
                "isSynthetic": False,
            },
            {
                "settlement_id": "ST002",
                "cashflow_id": "CF002",
                "amount": "20.00",
                "processing_state": "EXCEPTION",
                "exception_reason": "CANCELLATION_TECHNICAL_FAILURE",
                "isSynthetic": False,
            },
        ],
        "synthetic_cancellation": {
            "settlement_id": "ST003",
            "amount": "120.00",
            "processing_state": "EXCEPTION",
            "isSynthetic": True,
            "underlying_settlement_ids": ["ST001", "ST002"],
        },
    },
    # TERMINATED is sufficient to confirm completion. The tool must not read
    # the underlying settlement collection for this case.
    "FXLIFE002": {
        "trade": {
            "trade_id": "FXLIFE002",
            "product": "FX Forward",
            "status": "CANCELLED",
            "value_date": "2026-10-15",
        },
        "events": [
            {
                "event_id": "EV101",
                "event_type": "NEW",
                "event_status": "PROCESSED",
                "amount": "100.00",
            },
            {
                "event_id": "EV102",
                "event_type": "AMEND",
                "event_status": "PROCESSED",
                "original_amount": "100.00",
                "amended_amount": "120.00",
                "settlement_state_at_amendment": "SETTLED",
            },
            {
                "event_id": "EV103",
                "event_type": "CANCEL",
                "event_status": "PROCESSED",
            },
        ],
        "cashflows": [
            {
                "cashflow_id": "CF101",
                "source_event_id": "EV101",
                "currency": "USD",
                "amount": "100.00",
                "lifecycle_status": "DELETED",
            },
            {
                "cashflow_id": "CF102",
                "source_event_id": "EV102",
                "currency": "USD",
                "amount": "20.00",
                "lifecycle_status": "DELETED",
            },
        ],
        "settlements": [
            {
                "settlement_id": "ST101",
                "cashflow_id": "CF101",
                "amount": "100.00",
                "processing_state": "CANCELLED",
                "isSynthetic": False,
            },
            {
                "settlement_id": "ST102",
                "cashflow_id": "CF102",
                "amount": "20.00",
                "processing_state": "CANCELLED",
                "isSynthetic": False,
            },
        ],
        "synthetic_cancellation": {
            "settlement_id": "ST103",
            "amount": "120.00",
            "processing_state": "TERMINATED",
            "isSynthetic": True,
            "underlying_settlement_ids": ["ST101", "ST102"],
        },
    },
    # Amendment before settlement: it follows NEW-style settlement generation.
    # Cashflow amendment handling is the same action as in the post-settlement case.
    "FXLIFE003": {
        "trade": {
            "trade_id": "FXLIFE003",
            "product": "FX Forward",
            "status": "LIVE",
            "value_date": "2027-01-15",
        },
        "events": [
            {
                "event_id": "EV201",
                "event_type": "NEW",
                "event_status": "PROCESSED",
                "amount": "100.00",
            },
            {
                "event_id": "EV202",
                "event_type": "AMEND",
                "event_status": "PROCESSED",
                "original_amount": "100.00",
                "amended_amount": "120.00",
                "settlement_state_at_amendment": "CREATED",
            },
        ],
        "cashflows": [
            {
                "cashflow_id": "CF202",
                "source_event_id": "EV202",
                "currency": "USD",
                "amount": "120.00",
                "lifecycle_status": "ELIGIBLE",
            },
        ],
        "settlements": [
            {
                "settlement_id": "ST202",
                "cashflow_id": "CF202",
                "amount": "120.00",
                "processing_state": "CREATED",
                "isSynthetic": False,
            },
        ],
        "synthetic_cancellation": None,
    },
}


# Direct pre-settlement cancellation: no synthetic aggregate is needed.
LIFECYCLE_CASES["FXLIFE004"] = {
    "trade": {
        "trade_id": "FXLIFE004",
        "product": "FX Forward",
        "status": "CANCELLED",
        "value_date": "2027-01-15",
    },
    "events": [
        {
            "event_id": "EV401",
            "event_type": "NEW",
            "event_status": "PROCESSED",
            "amount": "100.00",
        },
        {
            "event_id": "EV402",
            "event_type": "CANCEL",
            "event_status": "PROCESSED",
        },
    ],
    "cashflows": [
        {
            "cashflow_id": "CF401",
            "source_event_id": "EV401",
            "currency": "USD",
            "amount": "100.00",
            "lifecycle_status": "DELETED",
        },
    ],
    "settlements": [
        {
            "settlement_id": "ST401",
            "cashflow_id": "CF401",
            "amount": "100.00",
            "processing_state": "CANCELLED",
            "isSynthetic": False,
        },
    ],
    "synthetic_cancellation": None,
}
