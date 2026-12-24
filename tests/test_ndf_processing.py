from decimal import Decimal

import pytest

from data.netting_database import NettingDatabase
from rules.netting_calculator import calculate_net_cashflow
from rules.ndf_processing import persist_ndf_cashflows
from rules.ndf_rules import (
    generate_ndf_create_cashflows,
    generate_ndf_fixing_cashflows,
)


def create_rows():
    return generate_ndf_create_cashflows(
        trade_id="NDF_LEDGER_01",
        child_trade_id="NDF_LEDGER_01-CRE",
        client_id="IBM",
        trading_account_id="FUND_A",
        fixing_date="2026-01-15",
        value_date="2026-01-19",
        deliverable_currency="USD",
        non_deliverable_currency="INR",
        cashflows=[
            {
                "cashflow_id": "NDF_LEDGER_01-CRE-USD",
                "currency": "USD",
                "amount": "1000.00",
                "direction": "PAY",
            },
            {
                "cashflow_id": "NDF_LEDGER_01-CRE-INR",
                "currency": "INR",
                "amount": "83000.00",
                "direction": "RECEIVE",
            },
        ],
    )


def fixing_rows(created):
    return generate_ndf_fixing_cashflows(
        created,
        child_trade_id="NDF_LEDGER_01-FXN",
        fixing_amounts=[
            {
                "cashflow_id": "NDF_LEDGER_01-FXN-USD",
                "currency": "USD",
                "amount": "950.00",
            },
            {
                "cashflow_id": "NDF_LEDGER_01-FXN-INR",
                "currency": "INR",
                "amount": "83000.00",
            },
        ],
    )


def netting_rule():
    return {
        "netting_rule_id": "NR_NDF",
        "master_account": "IBM_MASTER",
        "group_by_fields": ["currency", "value_date"],
    }


def query_currency(database, currency):
    key = (
        f"IBM|IBM_MASTER|{currency}|2026-01-19"
    )
    return database.query_cashflows("IBM", key, "NR_NDF")


def test_create_event_is_persisted_with_child_trade_reference():
    database = NettingDatabase()
    try:
        result = persist_ndf_cashflows(database, create_rows(), netting_rule())

        assert result["inserted_record_count"] == 2
        assert result["child_trade_id"] == "NDF_LEDGER_01-CRE"

        usd_rows = query_currency(database, "USD")
        inr_rows = query_currency(database, "INR")
        assert len(usd_rows) == 1
        assert len(inr_rows) == 1
        assert usd_rows[0]["ndf_event"] == "CRE"
        assert usd_rows[0]["child_trade_id"] == "NDF_LEDGER_01-CRE"
        assert usd_rows[0]["trade_id"] == "NDF_LEDGER_01"
        assert usd_rows[0]["fixing_date"] == "2026-01-15"
    finally:
        database.close()


def test_create_and_fixing_are_queried_and_netted_together():
    database = NettingDatabase()
    try:
        created = create_rows()
        fixing = fixing_rows(created)

        persist_ndf_cashflows(database, created, netting_rule())
        persist_ndf_cashflows(database, fixing, netting_rule())

        usd_rows = query_currency(database, "USD")
        inr_rows = query_currency(database, "INR")

        assert len(usd_rows) == 2
        assert len(inr_rows) == 2
        assert {row["ndf_event"] for row in usd_rows} == {"CRE", "FXN"}
        assert {row["child_trade_id"] for row in usd_rows} == {
            "NDF_LEDGER_01-CRE",
            "NDF_LEDGER_01-FXN",
        }
        assert len({row["netting_key"] for row in usd_rows}) == 1
        assert len({row["linkage_id"] for row in usd_rows}) == 1

        usd = calculate_net_cashflow(
            usd_rows, usd_rows[0]["netting_key"], "NR_NDF"
        )
        inr = calculate_net_cashflow(
            inr_rows, inr_rows[0]["netting_key"], "NR_NDF"
        )
        assert usd["amount"] == Decimal("50.00")
        assert usd["direction"] == "PAY"
        assert inr["amount"] == Decimal("0")
    finally:
        database.close()


def test_child_trade_id_does_not_split_the_netting_pool():
    database = NettingDatabase()
    try:
        created = create_rows()
        fixing = fixing_rows(created)
        persist_ndf_cashflows(database, created, netting_rule())
        persist_ndf_cashflows(database, fixing, netting_rule())

        rows = query_currency(database, "USD")
        assert {row["child_trade_id"] for row in rows} == {
            "NDF_LEDGER_01-CRE",
            "NDF_LEDGER_01-FXN",
        }
        assert len(rows) == 2
    finally:
        database.close()


def test_invalid_or_mixed_ndf_event_is_not_inserted():
    database = NettingDatabase()
    try:
        created = create_rows()
        mixed = [dict(created[0]), dict(created[1])]
        mixed[1]["child_trade_id"] = "OTHER-CHILD"

        with pytest.raises(ValueError, match="child_trade_id"):
            persist_ndf_cashflows(database, mixed, netting_rule())

        assert query_currency(database, "USD") == []
        assert query_currency(database, "INR") == []
    finally:
        database.close()
