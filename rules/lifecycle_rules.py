from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any


SYNTHETIC_TERMINAL_STATE = "TERMINATED"
SYNTHETIC_INCOMPLETE_STATES = {"CREATED", "EXCEPTION"}


def calculate_amendment_delta(
    original_amount: Decimal | str | int,
    amended_amount: Decimal | str | int,
) -> Decimal:
    """Return amended minus original amount using exact decimal arithmetic."""
    try:
        original = Decimal(str(original_amount))
        amended = Decimal(str(amended_amount))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("Amounts must be valid decimal values") from exc

    if not original.is_finite() or not amended.is_finite():
        raise ValueError("Amounts must be finite decimal values")

    return amended - original


def classify_amendment(
    original_amount: Decimal | str | int,
    amended_amount: Decimal | str | int,
    original_settlement_state: str | None,
) -> dict[str, Any]:
    """
    Select settlement-side amendment treatment.

    Trade and cashflow lifecycle processing is independent of settlement state.
    This function models only the settlement service decision.
    """
    delta = calculate_amendment_delta(original_amount, amended_amount)
    settled = original_settlement_state in {
        "SETTLED",
        "PARTIALLY_SETTLED",
        "COMPLETELY_SETTLED",
    }
    pre_settlement_states = {
        "CREATED",
        "AWAITING_SI",
        "RISK_CHECK_FAILED",
        "READY_TO_SETTLE",
        "INSTRUCTION_SENT",
        "EXCEPTION",
    }

    direction = (
        "INCREASE" if delta > 0
        else "DECREASE" if delta < 0
        else "NO_CHANGE"
    )

    if settled:
        return {
            "settlement_action": "CREATE_DELTA_SETTLEMENT",
            "delta_amount": str(delta),
            "delta_direction": direction,
            "cashflow_action": "APPLY_AMENDMENT_LIFECYCLE",
        }

    if original_settlement_state not in pre_settlement_states:
        return {
            "settlement_action": "UNKNOWN",
            "amount_change": str(delta),
            "amount_change_direction": direction,
            "cashflow_action": "APPLY_AMENDMENT_LIFECYCLE",
            "reason": "Original settlement state is not sufficient to select settlement treatment.",
        }

    return {
        "settlement_action": "CREATE_NEW_STYLE_SETTLEMENT",
        "amount_change": str(delta),
        "amount_change_direction": direction,
        "cashflow_action": "APPLY_AMENDMENT_LIFECYCLE",
    }


def investigate_synthetic_cancellation(
    synthetic_settlement: dict[str, Any],
    underlying_settlements: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    Assess a synthetic cancellation control record.

    TERMINATED is sufficient evidence of completion. For CREATED/EXCEPTION,
    every referenced underlying settlement must be checked. The synthetic
    aggregate is never counted as an additional financial settlement.
    """
    if synthetic_settlement.get("isSynthetic") is not True:
        raise ValueError("Settlement is not marked as synthetic")

    state = synthetic_settlement.get("processing_state")

    common = {
        "synthetic_settlement_id": synthetic_settlement.get("settlement_id"),
        "synthetic_state": state,
        "synthetic_state_consistent": state == SYNTHETIC_TERMINAL_STATE,
        "is_synthetic": True,
        "counts_as_financial_settlement": False,
        "aggregate_amount": str(synthetic_settlement.get("amount", "")),
    }

    if state == SYNTHETIC_TERMINAL_STATE:
        return {
            **common,
            "classification": "CANCELLATION_COMPLETE",
            "underlying_check_required": False,
            "underlying_settlements_checked": 0,
            "outstanding_settlement_ids": [],
            "reason": "Synthetic cancellation is TERMINATED.",
        }

    if state not in SYNTHETIC_INCOMPLETE_STATES:
        return {
            **common,
            "classification": "UNKNOWN_SYNTHETIC_STATE",
            "underlying_check_required": True,
            "underlying_settlements_checked": 0,
            "outstanding_settlement_ids": [],
            "reason": f"Unrecognised synthetic state: {state!r}.",
        }

    if underlying_settlements is None:
        return {
            **common,
            "classification": "UNDERLYING_CHECK_REQUIRED",
            "underlying_check_required": True,
            "underlying_settlements_checked": 0,
            "outstanding_settlement_ids": [],
            "reason": "Underlying settlements must be retrieved for an incomplete synthetic cancellation.",
        }

    referenced_ids = synthetic_settlement.get("underlying_settlement_ids")
    if not isinstance(referenced_ids, list) or not referenced_ids:
        return {
            **common,
            "classification": "MISSING_UNDERLYING_REFERENCES",
            "underlying_check_required": True,
            "underlying_settlements_checked": 0,
            "outstanding_settlement_ids": [],
            "reason": "Synthetic settlement has no underlying settlement references.",
        }

    by_id = {
        item.get("settlement_id"): item
        for item in underlying_settlements
        if isinstance(item, dict) and item.get("settlement_id")
    }

    outstanding: list[str] = []
    for settlement_id in referenced_ids:
        settlement = by_id.get(settlement_id)
        if settlement is None or settlement.get("processing_state") != "CANCELLED":
            outstanding.append(settlement_id)

    classification = (
        "CANCELLATION_COMPLETE"
        if not outstanding
        else "CANCELLATION_INCOMPLETE"
    )

    return {
        **common,
        "classification": classification,
        "underlying_check_required": True,
        "underlying_settlements_checked": len(referenced_ids),
        "outstanding_settlement_ids": outstanding,
        "reason": (
            "All referenced settlements are CANCELLED."
            if not outstanding
            else "One or more referenced settlements are missing or not CANCELLED."
        ),
    }


def count_financial_settlements(settlements: list[dict[str, Any]]) -> int:
    """Exclude synthetic aggregate/control records from financial counts."""
    return sum(
        1
        for item in settlements
        if isinstance(item, dict) and item.get("isSynthetic") is not True
    )



def investigate_direct_cancellation(
    cashflows: list[dict[str, Any]],
    settlements: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Assess a non-synthetic cancellation, normally used before settlement.

    Cashflow lifecycle state and settlement cancellation state are checked
    independently. Every financial settlement must be CANCELLED.
    """
    active_cashflows = [
        item.get("cashflow_id")
        for item in cashflows
        if isinstance(item, dict) and item.get("lifecycle_status") != "DELETED"
    ]
    outstanding_settlements = [
        item.get("settlement_id")
        for item in settlements
        if isinstance(item, dict)
        and item.get("isSynthetic") is not True
        and item.get("processing_state") != "CANCELLED"
    ]

    complete = not active_cashflows and not outstanding_settlements

    return {
        "classification": (
            "CANCELLATION_COMPLETE"
            if complete
            else "CANCELLATION_INCOMPLETE"
        ),
        "cancellation_type": "DIRECT",
        "cashflows_not_deleted": active_cashflows,
        "underlying_settlements_checked": len([
            item for item in settlements
            if isinstance(item, dict) and item.get("isSynthetic") is not True
        ]),
        "outstanding_settlement_ids": outstanding_settlements,
        "reason": (
            "Cashflows are deleted and all financial settlements are CANCELLED."
            if complete
            else "At least one cashflow is not deleted or one financial settlement is not CANCELLED."
        ),
    }
