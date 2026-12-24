"""Assign and persist NDF CREATE/FIXING rows into the netting ledger."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping, Sequence

from data.netting_database import NettingDatabase
from rules.netting_key import generate_netting_identity


def persist_ndf_cashflows(
    database: NettingDatabase,
    cashflows: Sequence[Mapping[str, Any]],
    netting_rule: Mapping[str, Any],
) -> dict[str, Any]:
    """Generate netting identities and insert two CRE or two FXN NDF rows.

    CRE and FXN child trade IDs are retained for traceability, but are not
    included in the configured netting key. Thus corresponding currency legs
    from both child trades are queried and settled as one netting pool.
    """
    if not isinstance(cashflows, Sequence) or isinstance(cashflows, (str, bytes)):
        raise TypeError("cashflows must be a sequence")
    if len(cashflows) != 2:
        raise ValueError("An NDF event must contain exactly two currency cashflows")

    rows: list[dict[str, Any]] = []
    for index, source in enumerate(cashflows):
        if not isinstance(source, Mapping):
            raise TypeError(f"cashflows[{index}] must be a mapping")
        row = deepcopy(dict(source))
        event = row.get("ndf_event")
        if event not in {"CRE", "FXN"}:
            raise ValueError("ndf_event must be CRE or FXN")
        if row.get("product") != "NDF":
            raise ValueError("cashflow product must be NDF")
        identity = generate_netting_identity(row, netting_rule)
        row.update(identity)
        rows.append(row)

    first = rows[0]
    currencies = {row.get("currency") for row in rows}
    if len(currencies) != 2:
        raise ValueError("NDF event must contain two different currencies")

    for row in rows[1:]:
        for field in (
            "trade_id",
            "client_id",
            "child_trade_id",
            "ndf_event",
            "fixing_date",
            "value_date",
            "deliverable_currency",
            "non_deliverable_currency",
            "netting_rule_id",
        ):
            if row.get(field) != first.get(field):
                raise ValueError(
                    f"NDF event rows must share the same {field}"
                )

    inserted_count = database.insert_cashflow_records(rows)
    return {
        "trade_id": first["trade_id"],
        "client_id": first["client_id"],
        "child_trade_id": first["child_trade_id"],
        "ndf_event": first["ndf_event"],
        "inserted_record_count": inserted_count,
        "cashflow_records": rows,
    }
