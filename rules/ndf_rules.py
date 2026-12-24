"""Minimal NDF CREATE and FIXING cashflow generation.

Middle Office supplies the fixing outcome amounts. Back Office does not
calculate an NDF rate or derive the deliverable amount.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping, Sequence


def _required_text(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return value.strip()


def _as_date(value: Any, field_name: str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError(f"{field_name} must be an ISO date") from exc
    raise ValueError(f"{field_name} must be a date or ISO date string")


def _as_amount(value: Any, field_name: str = "amount") -> Decimal:
    try:
        amount = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"{field_name} must be a valid decimal amount") from exc

    if not amount.is_finite() or amount < 0:
        raise ValueError(f"{field_name} must be finite and non-negative")
    return amount


def _direction(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError("direction must be PAY or RECEIVE")
    normalized = value.strip().upper()
    if normalized not in {"PAY", "RECEIVE"}:
        raise ValueError("direction must be PAY or RECEIVE")
    return normalized


def _opposite_direction(direction: str) -> str:
    return "RECEIVE" if direction == "PAY" else "PAY"


def _validate_currency_pair(
    deliverable_currency: Any,
    non_deliverable_currency: Any,
) -> tuple[str, str]:
    deliverable = _required_text(deliverable_currency, "deliverable_currency").upper()
    non_deliverable = _required_text(
        non_deliverable_currency, "non_deliverable_currency"
    ).upper()
    if deliverable == non_deliverable:
        raise ValueError("Deliverable and non-deliverable currencies must differ")
    return deliverable, non_deliverable


def generate_ndf_create_cashflows(
    trade_id: str,
    child_trade_id: str,
    client_id: str,
    trading_account_id: str,
    fixing_date: date | str,
    value_date: date | str,
    deliverable_currency: str,
    non_deliverable_currency: str,
    cashflows: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Generate the two CRE cashflows using amounts/directions from trade data."""
    trade_id = _required_text(trade_id, "trade_id")
    child_trade_id = _required_text(child_trade_id, "child_trade_id")
    client_id = _required_text(client_id, "client_id")
    trading_account_id = _required_text(trading_account_id, "trading_account_id")
    fixing = _as_date(fixing_date, "fixing_date")
    value = _as_date(value_date, "value_date")
    if fixing > value:
        raise ValueError("fixing_date must be on or before value_date")

    deliverable, non_deliverable = _validate_currency_pair(
        deliverable_currency, non_deliverable_currency
    )
    if not isinstance(cashflows, Sequence) or isinstance(cashflows, (str, bytes)):
        raise TypeError("cashflows must be a sequence")
    if len(cashflows) != 2:
        raise ValueError("NDF CREATE must contain exactly two cashflows")

    expected_currencies = {deliverable, non_deliverable}
    generated: list[dict[str, Any]] = []
    seen_currencies: set[str] = set()
    seen_ids: set[str] = set()

    for index, leg in enumerate(cashflows):
        if not isinstance(leg, Mapping):
            raise TypeError(f"cashflows[{index}] must be a mapping")

        cashflow_id = _required_text(leg.get("cashflow_id"), "cashflow_id")
        currency = _required_text(leg.get("currency"), "currency").upper()
        if currency not in expected_currencies or currency in seen_currencies:
            raise ValueError("CREATE must contain one cashflow for each NDF currency")
        if cashflow_id in seen_ids:
            raise ValueError("cashflow_id values must be unique")

        amount = _as_amount(leg.get("amount"))
        direction = _direction(leg.get("direction"))
        seen_currencies.add(currency)
        seen_ids.add(cashflow_id)

        generated.append({
            "cashflow_id": cashflow_id,
            "trade_id": trade_id,
            "child_trade_id": child_trade_id,
            "ndf_event": "CRE",
            "client_id": client_id,
            "trading_account_id": trading_account_id,
            "product": "NDF",
            "currency": currency,
            "amount": format(amount, "f"),
            "direction": direction,
            "fixing_date": fixing.isoformat(),
            "value_date": value.isoformat(),
            "deliverable_currency": deliverable,
            "non_deliverable_currency": non_deliverable,
            # CRE and FXN are NDF child events; ledger cashflow_event remains
            # NEW so the existing netting calculator treats both as additions.
            "cashflow_event": "NEW",
            "cashflow_status": "NEW",
        })

    if seen_currencies != expected_currencies:
        raise ValueError("CREATE must contain one cashflow for each NDF currency")

    return generated


def generate_ndf_fixing_cashflows(
    create_cashflows: Sequence[Mapping[str, Any]],
    child_trade_id: str,
    fixing_amounts: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Generate FXN rows using Middle Office amounts and opposite directions.

    The non-deliverable currency amount must equal its CRE amount so the two
    opposite-direction cashflows net to zero. The deliverable amount is taken
    exactly as supplied by Middle Office; this function performs no rate math.
    """
    child_trade_id = _required_text(child_trade_id, "child_trade_id")

    if not isinstance(create_cashflows, Sequence) or isinstance(
        create_cashflows, (str, bytes)
    ):
        raise TypeError("create_cashflows must be a sequence")
    if not isinstance(fixing_amounts, Sequence) or isinstance(
        fixing_amounts, (str, bytes)
    ):
        raise TypeError("fixing_amounts must be a sequence")
    if len(create_cashflows) != 2 or len(fixing_amounts) != 2:
        raise ValueError("NDF FIXING must correspond to exactly two CREATE cashflows")

    create_by_currency: dict[str, Mapping[str, Any]] = {}
    for index, row in enumerate(create_cashflows):
        if not isinstance(row, Mapping):
            raise TypeError(f"create_cashflows[{index}] must be a mapping")
        if row.get("ndf_event") != "CRE":
            raise ValueError("create_cashflows must contain CRE rows")
        currency = _required_text(row.get("currency"), "currency").upper()
        if currency in create_by_currency:
            raise ValueError("CREATE cashflows must have distinct currencies")
        create_by_currency[currency] = row

    first = next(iter(create_by_currency.values()))
    non_deliverable = _required_text(
        first.get("non_deliverable_currency"), "non_deliverable_currency"
    ).upper()

    generated: list[dict[str, Any]] = []
    seen_currencies: set[str] = set()
    seen_ids: set[str] = set()

    for index, fixing_leg in enumerate(fixing_amounts):
        if not isinstance(fixing_leg, Mapping):
            raise TypeError(f"fixing_amounts[{index}] must be a mapping")

        currency = _required_text(fixing_leg.get("currency"), "currency").upper()
        if currency not in create_by_currency or currency in seen_currencies:
            raise ValueError("FIXING must contain one cashflow for each CREATE currency")

        cashflow_id = _required_text(fixing_leg.get("cashflow_id"), "cashflow_id")
        if cashflow_id in seen_ids:
            raise ValueError("FXN cashflow_id values must be unique")

        create_row = create_by_currency[currency]
        amount = _as_amount(fixing_leg.get("amount"))
        create_amount = _as_amount(create_row.get("amount"))
        if currency == non_deliverable and amount != create_amount:
            raise ValueError(
                "Non-deliverable currency FIXING amount must equal CREATE amount"
            )

        create_direction = _direction(create_row.get("direction"))
        fixing_row = dict(create_row)
        fixing_row.update({
            "cashflow_id": cashflow_id,
            "child_trade_id": child_trade_id,
            "ndf_event": "FXN",
            "amount": format(amount, "f"),
            "direction": _opposite_direction(create_direction),
            "cashflow_event": "NEW",
            "cashflow_status": "NEW",
            "source_cashflow_id": create_row["cashflow_id"],
        })
        generated.append(fixing_row)
        seen_currencies.add(currency)
        seen_ids.add(cashflow_id)

    if seen_currencies != set(create_by_currency):
        raise ValueError("FIXING must contain one cashflow for each CREATE currency")

    return generated
