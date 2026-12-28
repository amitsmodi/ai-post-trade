"""Incremental netting calculation over the netting cashflow ledger.

The ledger is first restricted to one netting_key + netting_rule_id. Amounts
are unsigned Decimal values. PAY and RECEIVE are accumulated independently
from the Owner/Firm perspective.

Lifecycle effects:
- NEW/NEW and AMEND/NEW: add to the relevant direction.
- NEW/CANCELLED and AMEND/CANCELLED: reverse the relevant direction.
- DELETE rows: no contribution.

The aggregation dimensions are direction, cashflow_event and cashflow_status.
"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping


VALID_DIRECTIONS = {"PAY", "RECEIVE"}
VALID_EVENTS = {"NEW", "AMEND", "DELETE"}
VALID_STATUSES = {"NEW", "CANCELLED"}

_BUCKET_MULTIPLIER = {
    ("NEW", "NEW"): 1,
    ("NEW", "CANCELLED"): -1,
    ("AMEND", "NEW"): 1,
    ("AMEND", "CANCELLED"): -1,
    ("DELETE", "NEW"): 0,
    ("DELETE", "CANCELLED"): 0,
}


def _as_decimal(value: Any, field_name: str = "amount") -> Decimal:
    """Convert a numeric amount to a finite, non-negative Decimal."""
    try:
        amount = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"{field_name} must be a valid decimal amount") from exc

    if not amount.is_finite():
        raise ValueError(f"{field_name} must be finite")
    if amount < 0:
        raise ValueError(f"{field_name} must be unsigned and non-negative")

    return amount


def _normalized_code(value: Any, field_name: str, allowed: set[str]) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be a string")

    normalized = value.strip().upper()
    if normalized not in allowed:
        raise ValueError(
            f"Unsupported {field_name}: {value!r}. Expected one of {sorted(allowed)}"
        )

    return normalized


def aggregate_netting_buckets(
    cashflow_records: list[Mapping[str, Any]],
    netting_key: str,
    netting_rule_id: str,
) -> dict[tuple[str, str, str], Decimal]:
    """Aggregate selected ledger rows by direction, event and status.

    Only records with the requested netting_key and netting_rule_id are
    included. Up to twelve distinct aggregation buckets can result.
    """
    if not isinstance(cashflow_records, list):
        raise TypeError("cashflow_records must be a list")
    if not isinstance(netting_key, str) or not netting_key:
        raise ValueError("netting_key must be a non-empty string")
    if not isinstance(netting_rule_id, str) or not netting_rule_id.strip():
        raise ValueError("netting_rule_id must be a non-empty string")

    buckets: defaultdict[tuple[str, str, str], Decimal] = defaultdict(Decimal)
    matched_count = 0

    for index, record in enumerate(cashflow_records):
        if not isinstance(record, Mapping):
            raise TypeError(f"Cashflow record at index {index} must be a mapping")

        if (
            record.get("netting_key") != netting_key
            or record.get("netting_rule_id") != netting_rule_id
        ):
            continue

        matched_count += 1
        direction = _normalized_code(
            record.get("direction"), "direction", VALID_DIRECTIONS
        )
        event = _normalized_code(
            record.get("cashflow_event"), "cashflow_event", VALID_EVENTS
        )
        status = _normalized_code(
            record.get("cashflow_status"), "cashflow_status", VALID_STATUSES
        )
        amount = _as_decimal(record.get("amount"))

        buckets[(direction, event, status)] += amount

    if matched_count == 0:
        raise ValueError(
            "No cashflow records found for the requested netting_key and netting_rule_id"
        )

    return dict(buckets)


def calculate_net_cashflow(
    cashflow_records: list[Mapping[str, Any]],
    netting_key: str,
    netting_rule_id: str,
    zero_amount_direction: str = "PAY",
) -> dict[str, Any]:
    """Calculate one net cashflow for a netting identity.

    zero_amount_direction is a deterministic convention for a zero result.
    Callers may pass the previous net version's direction to preserve it.
    Direction is always from the Owner/Firm perspective.
    """
    zero_direction = _normalized_code(
        zero_amount_direction, "zero_amount_direction", VALID_DIRECTIONS
    )

    buckets = aggregate_netting_buckets(
        cashflow_records=cashflow_records,
        netting_key=netting_key,
        netting_rule_id=netting_rule_id,
    )

    directional_totals = {
        "PAY": Decimal("0"),
        "RECEIVE": Decimal("0"),
    }

    for (direction, event, status), bucket_amount in buckets.items():
        multiplier = _BUCKET_MULTIPLIER[(event, status)]
        directional_totals[direction] += bucket_amount * multiplier

    # A reversal without a corresponding prior contribution indicates an
    # inconsistent ledger. Never silently flip that into the opposite side.
    for direction, total in directional_totals.items():
        if total < 0:
            raise ValueError(
                f"Netting ledger is inconsistent: {direction} reversals "
                "exceed recorded contributions"
            )

    pay_total = directional_totals["PAY"]
    receive_total = directional_totals["RECEIVE"]

    if pay_total > receive_total:
        net_direction = "PAY"
        net_amount = pay_total - receive_total
    elif receive_total > pay_total:
        net_direction = "RECEIVE"
        net_amount = receive_total - pay_total
    else:
        net_direction = zero_direction
        net_amount = Decimal("0")

    bucket_details = [
        {
            "direction": direction,
            "cashflow_event": event,
            "cashflow_status": status,
            "aggregated_amount": amount,
            "contribution_multiplier": _BUCKET_MULTIPLIER[(event, status)],
            "net_contribution": amount * _BUCKET_MULTIPLIER[(event, status)],
        }
        for (direction, event, status), amount in sorted(buckets.items())
    ]

    return {
        "netting_key": netting_key,
        "netting_rule_id": netting_rule_id,
        "pay_total": pay_total,
        "receive_total": receive_total,
        "amount": net_amount,
        "direction": net_direction,
        "zero_amount": net_amount == 0,
        "zero_amount_direction_convention": (
            zero_direction if net_amount == 0 else None
        ),
        "aggregation_bucket_count": len(buckets),
        "cashflow_record_count": sum(
            1
            for record in cashflow_records
            if isinstance(record, Mapping)
            and record.get("netting_key") == netting_key
            and record.get("netting_rule_id") == netting_rule_id
        ),
        "bucket_details": bucket_details,
    }
