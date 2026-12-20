from data.lifecycle_mock_data import LIFECYCLE_CASES
from rules.lifecycle_rules import (
    calculate_amendment_delta,
    classify_amendment,
    investigate_synthetic_cancellation,
    investigate_direct_cancellation,
)


def get_lifecycle_investigation_data(trade_id: str) -> dict:
    """Return lifecycle evidence and deterministic amendment/cancellation analysis."""
    case = LIFECYCLE_CASES.get(trade_id)
    if case is None:
        return {
            "found": False,
            "trade_id": trade_id,
            "lifecycle_events": [],
            "cashflows": [],
            "amendment_analyses": [],
            "synthetic_cancellation": None,
        }

    amendment_analyses = []
    for event in case["events"]:
        if event.get("event_type") != "AMEND":
            continue

        original_amount = event.get("original_amount")
        amended_amount = event.get("amended_amount")
        if original_amount is None or amended_amount is None:
            continue

        analysis = classify_amendment(
            original_amount=original_amount,
            amended_amount=amended_amount,
            original_settlement_state=event.get("settlement_state_at_amendment"),
        )
        amendment_analyses.append({
            "event_id": event.get("event_id"),
            "delta_amount": str(
                calculate_amendment_delta(original_amount, amended_amount)
            ),
            **analysis,
        })

    synthetic = case.get("synthetic_cancellation")
    cancellation_analysis = None
    if synthetic is not None:
        # TERMINATED is conclusive. Do not even pass the underlying records to
        # the rule function in this path.
        if synthetic.get("processing_state") == "TERMINATED":
            cancellation_analysis = investigate_synthetic_cancellation(synthetic)
        else:
            underlying = [
                settlement
                for settlement in case["settlements"]
                if settlement.get("settlement_id")
                in synthetic.get("underlying_settlement_ids", [])
            ]
            cancellation_analysis = investigate_synthetic_cancellation(
                synthetic,
                underlying_settlements=underlying,
            )
    elif any(event.get("event_type") == "CANCEL" for event in case["events"]):
        cancellation_analysis = investigate_direct_cancellation(
            cashflows=case["cashflows"],
            settlements=case["settlements"],
        )

    return {
        "found": True,
        "trade_id": trade_id,
        "lifecycle_events": case["events"],
        "cashflows": case["cashflows"],
        "financial_settlements": [
            settlement
            for settlement in case["settlements"]
            if settlement.get("isSynthetic") is not True
        ],
        "amendment_analyses": amendment_analyses,
        "synthetic_cancellation": synthetic,
        "cancellation_analysis": cancellation_analysis,
    }
