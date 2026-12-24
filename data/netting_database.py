"""Small SQLite in-memory store for the netting cashflow ledger.

This training database exists for the lifetime of the Python process.
Amounts are stored as TEXT to preserve Decimal precision.
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime
from decimal import Decimal
from threading import RLock
from typing import Any, Mapping, Sequence


_LEDGER_COLUMNS = (
    "cashflow_id",
    "client_id",
    "trading_account_id",
    "amount",
    "currency",
    "direction",
    "value_date",
    "product",
    "cashflow_event",
    "cashflow_status",
    "trade_id",
    "child_trade_id",
    "ndf_event",
    "fixing_date",
    "deliverable_currency",
    "non_deliverable_currency",
    "source_cashflow_id",
    "netting_key",
    "netting_rule_id",
    "linkage_id",
)
_REQUIRED_COLUMNS = (
    "cashflow_id",
    "client_id",
    "amount",
    "currency",
    "direction",
    "value_date",
    "cashflow_event",
    "cashflow_status",
    "netting_key",
    "netting_rule_id",
    "linkage_id",
)


def _db_value(value: Any) -> Any:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return value


class NettingDatabase:
    """Thread-safe wrapper around one SQLite in-memory connection."""

    def __init__(self) -> None:
        self._connection = sqlite3.connect(":memory:", check_same_thread=False)
        self._connection.row_factory = sqlite3.Row
        self._lock = RLock()
        self._create_schema()

    def _create_schema(self) -> None:
        with self._lock:
            self._connection.execute(
                """
                CREATE TABLE netting_cashflows (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    cashflow_id TEXT NOT NULL,
                    client_id TEXT NOT NULL,
                    trading_account_id TEXT,
                    amount TEXT NOT NULL,
                    currency TEXT NOT NULL,
                    direction TEXT NOT NULL,
                    value_date TEXT NOT NULL,
                    product TEXT,
                    cashflow_event TEXT NOT NULL,
                    cashflow_status TEXT NOT NULL,
                    trade_id TEXT,
                    child_trade_id TEXT,
                    ndf_event TEXT,
                    fixing_date TEXT,
                    deliverable_currency TEXT,
                    non_deliverable_currency TEXT,
                    source_cashflow_id TEXT,
                    netting_key TEXT NOT NULL,
                    netting_rule_id TEXT NOT NULL,
                    linkage_id TEXT NOT NULL
                )
                """
            )
            self._connection.execute(
                """
                CREATE INDEX idx_netting_cashflow_identity
                ON netting_cashflows (client_id, netting_key, netting_rule_id)
                """
            )
            self._connection.commit()

    def insert_cashflow_records(
        self,
        records: Sequence[Mapping[str, Any]],
    ) -> int:
        """Insert ledger rows after validating the entire input batch."""
        if not isinstance(records, Sequence) or isinstance(records, (str, bytes)):
            raise TypeError("records must be a sequence of mappings")

        rows: list[tuple[Any, ...]] = []
        for index, record in enumerate(records):
            if not isinstance(record, Mapping):
                raise TypeError(f"Record at index {index} must be a mapping")

            missing = [
                field
                for field in _REQUIRED_COLUMNS
                if record.get(field) is None or str(record.get(field)).strip() == ""
            ]
            if missing:
                raise ValueError(
                    f"Record at index {index} is missing required fields: "
                    + ", ".join(missing)
                )

            rows.append(tuple(
                _db_value(record.get(column))
                for column in _LEDGER_COLUMNS
            ))

        if not rows:
            return 0

        placeholders = ", ".join("?" for _ in _LEDGER_COLUMNS)
        columns = ", ".join(_LEDGER_COLUMNS)
        sql = f"INSERT INTO netting_cashflows ({columns}) VALUES ({placeholders})"

        with self._lock:
            self._connection.executemany(sql, rows)
            self._connection.commit()

        return len(rows)

    def query_cashflows(
        self,
        client_id: str,
        netting_key: str,
        netting_rule_id: str,
    ) -> list[dict[str, Any]]:
        """Query one client-scoped netting pool using bound SQL parameters."""
        for field_name, value in {
            "client_id": client_id,
            "netting_key": netting_key,
            "netting_rule_id": netting_rule_id,
        }.items():
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} must be a non-empty string")

        sql = """
            SELECT id, cashflow_id, client_id, trading_account_id, amount,
                   currency, direction, value_date, product, cashflow_event,
                   cashflow_status, trade_id, child_trade_id, ndf_event,
                   fixing_date, deliverable_currency, non_deliverable_currency,
                   source_cashflow_id, netting_key, netting_rule_id, linkage_id
            FROM netting_cashflows
            WHERE client_id = ? AND netting_key = ? AND netting_rule_id = ?
            ORDER BY id
        """
        with self._lock:
            rows = self._connection.execute(
                sql, (client_id, netting_key, netting_rule_id)
            ).fetchall()
        return [dict(row) for row in rows]

    def get_active_cashflow_record(
        self,
        client_id: str,
        cashflow_id: str,
    ) -> dict[str, Any] | None:
        """Return the latest active version for this client/cashflow.

        Read the latest ledger row first. Filtering out cancelled or DELETE
        rows in SQL would expose an older NEW row and incorrectly make a
        deleted cashflow appear active.
        """
        for field_name, value in {
            "client_id": client_id,
            "cashflow_id": cashflow_id,
        }.items():
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} must be a non-empty string")

        sql = """
            SELECT id, cashflow_id, client_id, trading_account_id, amount,
                   currency, direction, value_date, product, cashflow_event,
                   cashflow_status, trade_id, child_trade_id, ndf_event,
                   fixing_date, deliverable_currency, non_deliverable_currency,
                   source_cashflow_id, netting_key, netting_rule_id, linkage_id
            FROM netting_cashflows
            WHERE client_id = ?
              AND cashflow_id = ?
            ORDER BY id DESC
            LIMIT 1
        """
        with self._lock:
            row = self._connection.execute(
                sql, (client_id, cashflow_id)
            ).fetchone()

        if row is None:
            return None

        latest = dict(row)
        if str(latest["cashflow_status"]).strip().upper() != "NEW":
            return None
        if str(latest["cashflow_event"]).strip().upper() == "DELETE":
            return None

        return latest

    def query_ndf_cashflows(self, trade_id: str) -> list[dict[str, Any]]:
        """Retrieve all persisted NDF child cashflows for one parent trade."""
        if not isinstance(trade_id, str) or not trade_id.strip():
            raise ValueError("trade_id must be a non-empty string")

        sql = """
            SELECT id, cashflow_id, client_id, trading_account_id, amount,
                   currency, direction, value_date, product, cashflow_event,
                   cashflow_status, trade_id, child_trade_id, ndf_event,
                   fixing_date, deliverable_currency, non_deliverable_currency,
                   source_cashflow_id, netting_key, netting_rule_id, linkage_id
            FROM netting_cashflows
            WHERE trade_id = ?
              AND UPPER(product) = 'NDF'
            ORDER BY id
        """
        with self._lock:
            rows = self._connection.execute(sql, (trade_id,)).fetchall()
        return [dict(row) for row in rows]

    def close(self) -> None:
        with self._lock:
            self._connection.close()


def build_seed_records() -> list[dict[str, Any]]:
    """Return four rows for shared, independent and separate-client pools."""
    shared_key = "IBM|IBM_SHARED_MASTER|USD|2026-01-15"
    account_c_key = "IBM|IBM_C_MASTER|USD|2026-01-15"
    acme_key = "ACME|ACME_MASTER|USD|2026-01-15"

    return [
        {
            "cashflow_id": "CF_A", "client_id": "IBM",
            "trading_account_id": "ACC_A", "amount": "100.00",
            "currency": "USD", "direction": "PAY",
            "value_date": "2026-01-15", "product": "FX_SPOT",
            "cashflow_event": "NEW", "cashflow_status": "NEW",
            "netting_key": shared_key, "netting_rule_id": "NR_SHARED_AB",
            "linkage_id": r"IBM\|IBM_SHARED_MASTER\|USD\|2026-01-15|NR_SHARED_AB",
        },
        {
            "cashflow_id": "CF_B", "client_id": "IBM",
            "trading_account_id": "ACC_B", "amount": "70.00",
            "currency": "USD", "direction": "RECEIVE",
            "value_date": "2026-01-15", "product": "FX_SPOT",
            "cashflow_event": "NEW", "cashflow_status": "NEW",
            "netting_key": shared_key, "netting_rule_id": "NR_SHARED_AB",
            "linkage_id": r"IBM\|IBM_SHARED_MASTER\|USD\|2026-01-15|NR_SHARED_AB",
        },
        {
            "cashflow_id": "CF_C", "client_id": "IBM",
            "trading_account_id": "ACC_C", "amount": "40.00",
            "currency": "USD", "direction": "PAY",
            "value_date": "2026-01-15", "product": "FX_SPOT",
            "cashflow_event": "NEW", "cashflow_status": "NEW",
            "netting_key": account_c_key, "netting_rule_id": "NR_C",
            "linkage_id": r"IBM\|IBM_C_MASTER\|USD\|2026-01-15|NR_C",
        },
        {
            "cashflow_id": "CF_ACME", "client_id": "ACME",
            "trading_account_id": "ACC_A", "amount": "90.00",
            "currency": "USD", "direction": "RECEIVE",
            "value_date": "2026-01-15", "product": "FX_SPOT",
            "cashflow_event": "NEW", "cashflow_status": "NEW",
            "netting_key": acme_key, "netting_rule_id": "NR_ACME",
            "linkage_id": r"ACME\|ACME_MASTER\|USD\|2026-01-15|NR_ACME",
        },
    ]


NETTING_DATABASE = NettingDatabase()
NETTING_DATABASE.insert_cashflow_records(build_seed_records())
