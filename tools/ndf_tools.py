"""Database-backed NDF operational break tool."""

from __future__ import annotations

from datetime import date
from typing import Any

from data.netting_database import NETTING_DATABASE, NettingDatabase
from rules.ndf_breaks import detect_missing_ndf_fixing_break


def get_missing_ndf_fixing_break(
    trade_id: str,
    as_of_date: date | str,
    database: NettingDatabase | None = None,
) -> dict[str, Any]:
    """Query persisted NDF child cashflows and evaluate the fixing break."""
    selected_database = database or NETTING_DATABASE
    cashflows = selected_database.query_ndf_cashflows(trade_id)
    return detect_missing_ndf_fixing_break(
        trade_id=trade_id,
        cashflow_records=cashflows,
        as_of_date=as_of_date,
    )
