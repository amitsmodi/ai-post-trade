"""MCP-facing tools for querying the in-memory netting ledger."""

from __future__ import annotations

from data.netting_database import NETTING_DATABASE


def get_netting_cashflows(
    client_id: str,
    netting_key: str,
    netting_rule_id: str,
) -> dict:
    """Retrieve cashflow ledger rows for one client-scoped netting pool."""
    records = NETTING_DATABASE.query_cashflows(
        client_id=client_id,
        netting_key=netting_key,
        netting_rule_id=netting_rule_id,
    )

    return {
        "client_id": client_id,
        "netting_key": netting_key,
        "netting_rule_id": netting_rule_id,
        "record_count": len(records),
        "cashflow_records": records,
    }
