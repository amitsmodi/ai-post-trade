"""Operational break detection for missing NDF fixing cashflows."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Mapping, Sequence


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


def detect_missing_ndf_fixing_break(
    trade_id: str,
    cashflow_records: Sequence[Mapping[str, Any]],
    as_of_date: date | str,
) -> dict[str, Any]:
    """Raise an Operations break from the day after fixing if FXN legs are absent.

    The expected FXN currencies come from the two CRE cashflows. A break is
    returned when one or both expected FXN currency rows are missing. FXN rows
    count as received only while their ledger status and cashflow event are NEW.
    """
    if not isinstance(trade_id, str) or not trade_id.strip():
        raise ValueError("trade_id must be a non-empty string")
    if not isinstance(cashflow_records, Sequence) or isinstance(
        cashflow_records, (str, bytes)
    ):
        raise TypeError("cashflow_records must be a sequence")

    check_date = _as_date(as_of_date, "as_of_date")
    rows: list[Mapping[str, Any]] = []
    for index, row in enumerate(cashflow_records):
        if not isinstance(row, Mapping):
            raise TypeError(f"cashflow_records[{index}] must be a mapping")
        if row.get("trade_id") == trade_id and str(row.get("product", "")).upper() == "NDF":
            rows.append(row)

    # The SQLite query is ordered by insertion ID. Retain only the latest
    # persisted version of each cashflow so a later CANCELLED row supersedes
    # the earlier NEW row without deleting audit history.
    latest_by_cashflow_id: dict[str, Mapping[str, Any]] = {}
    rows_without_id: list[Mapping[str, Any]] = []
    for row in rows:
        cashflow_id = row.get("cashflow_id")
        if isinstance(cashflow_id, str) and cashflow_id:
            latest_by_cashflow_id[cashflow_id] = row
        else:
            rows_without_id.append(row)
    latest_rows = list(latest_by_cashflow_id.values()) + rows_without_id

    create_rows = [
        row for row in latest_rows
        if str(row.get("ndf_event", "")).upper() == "CRE"
        and str(row.get("cashflow_status", "NEW")).upper() == "NEW"
        and str(row.get("cashflow_event", "NEW")).upper() != "DELETE"
    ]

    if not create_rows:
        return {
            "trade_id": trade_id,
            "break_found": False,
            "reason": "NO_NDF_CREATE_RECORDS",
            "break": None,
        }

    expected_currencies = {
        str(row.get("currency", "")).strip().upper()
        for row in create_rows
    }
    if len(create_rows) != 2 or "" in expected_currencies or len(expected_currencies) != 2:
        raise ValueError("NDF CREATE must contain exactly two distinct currency legs")

    fixing_dates = {
        _as_date(row.get("fixing_date"), "fixing_date")
        for row in create_rows
    }
    if len(fixing_dates) != 1:
        raise ValueError("NDF CREATE rows must share the same fixing_date")

    fixing_date = next(iter(fixing_dates))
    break_due_date = fixing_date + timedelta(days=1)

    if check_date < break_due_date:
        return {
            "trade_id": trade_id,
            "break_found": False,
            "reason": "FIXING_DATE_NOT_PASSED",
            "fixing_date": fixing_date.isoformat(),
            "break_due_date": break_due_date.isoformat(),
            "break": None,
        }

    received_currencies = {
        str(row.get("currency", "")).strip().upper()
        for row in latest_rows
        if str(row.get("ndf_event", "")).upper() == "FXN"
        and str(row.get("cashflow_status", "")).upper() == "NEW"
        and str(row.get("cashflow_event", "")).upper() == "NEW"
    }
    missing_currencies = sorted(expected_currencies - received_currencies)

    if not missing_currencies:
        return {
            "trade_id": trade_id,
            "break_found": False,
            "reason": "FIXING_RECEIVED",
            "fixing_date": fixing_date.isoformat(),
            "break_due_date": break_due_date.isoformat(),
            "break": None,
        }

    operational_break = {
        "break_code": "MISSING_FIXING_LEG",
        "description": "Missing fixing leg",
        "status": "OPEN",
        "owner": "OPERATIONS",
        "trade_id": trade_id,
        "fixing_date": fixing_date.isoformat(),
        "detected_date": check_date.isoformat(),
        "missing_currencies": missing_currencies,
        "action": "Contact Middle Office (MO) to obtain and process the NDF fixing.",
    }
    return {
        "trade_id": trade_id,
        "break_found": True,
        "reason": "FIXING_LEG_MISSING",
        "fixing_date": fixing_date.isoformat(),
        "break_due_date": break_due_date.isoformat(),
        "break": operational_break,
    }
