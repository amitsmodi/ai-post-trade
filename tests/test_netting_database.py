from decimal import Decimal

import pytest

from data.netting_database import NettingDatabase, build_seed_records
from rules.netting_calculator import calculate_net_cashflow
from tools.netting_tools import get_netting_cashflows


SHARED_KEY = "IBM|IBM_SHARED_MASTER|USD|2026-01-15"


def test_database_seed_contains_expected_ledger_rows():
    database = NettingDatabase()
    try:
        inserted = database.insert_cashflow_records(build_seed_records())
        assert inserted == 4
        records = database.query_cashflows("IBM", SHARED_KEY, "NR_SHARED_AB")
        assert len(records) == 2
        assert {row["cashflow_id"] for row in records} == {"CF_A", "CF_B"}
    finally:
        database.close()


def test_query_filters_by_client_and_netting_identity():
    database = NettingDatabase()
    try:
        database.insert_cashflow_records(build_seed_records())
        ibm_rows = database.query_cashflows("IBM", SHARED_KEY, "NR_SHARED_AB")
        acme_rows = database.query_cashflows(
            "ACME", "ACME|ACME_MASTER|USD|2026-01-15", "NR_ACME"
        )
        assert all(row["client_id"] == "IBM" for row in ibm_rows)
        assert all(row["client_id"] == "ACME" for row in acme_rows)
        assert {row["cashflow_id"] for row in ibm_rows}.isdisjoint(
            {row["cashflow_id"] for row in acme_rows}
        )
    finally:
        database.close()


def test_query_returns_empty_list_when_pool_does_not_exist():
    database = NettingDatabase()
    try:
        assert database.query_cashflows("IBM", "MISSING_KEY", "MISSING_RULE") == []
    finally:
        database.close()


def test_query_parameters_are_not_interpreted_as_sql():
    database = NettingDatabase()
    try:
        database.insert_cashflow_records(build_seed_records())
        records = database.query_cashflows(
            "IBM' OR '1'='1", SHARED_KEY, "NR_SHARED_AB"
        )
        assert records == []
        assert len(database.query_cashflows("IBM", SHARED_KEY, "NR_SHARED_AB")) == 2
    finally:
        database.close()


def test_insert_validates_all_rows_before_writing():
    database = NettingDatabase()
    try:
        records = build_seed_records()
        invalid = dict(records[0])
        invalid.pop("client_id")
        with pytest.raises(ValueError, match="client_id"):
            database.insert_cashflow_records([records[0], invalid])
        assert database.query_cashflows("IBM", SHARED_KEY, "NR_SHARED_AB") == []
    finally:
        database.close()


def test_query_rejects_blank_identity_fields():
    database = NettingDatabase()
    try:
        with pytest.raises(ValueError, match="client_id"):
            database.query_cashflows("", SHARED_KEY, "NR_SHARED_AB")
        with pytest.raises(ValueError, match="netting_key"):
            database.query_cashflows("IBM", " ", "NR_SHARED_AB")
        with pytest.raises(ValueError, match="netting_rule_id"):
            database.query_cashflows("IBM", SHARED_KEY, "")
    finally:
        database.close()


def test_mcp_tool_uses_process_level_in_memory_database():
    result = get_netting_cashflows("IBM", SHARED_KEY, "NR_SHARED_AB")
    assert result["record_count"] == 2
    assert {row["cashflow_id"] for row in result["cashflow_records"]} == {
        "CF_A", "CF_B"
    }


def test_sql_query_result_flows_into_existing_calculator():
    result = get_netting_cashflows("IBM", SHARED_KEY, "NR_SHARED_AB")
    calculation = calculate_net_cashflow(
        result["cashflow_records"],
        result["netting_key"],
        result["netting_rule_id"],
    )
    assert calculation["pay_total"] == Decimal("100.00")
    assert calculation["receive_total"] == Decimal("70.00")
    assert calculation["amount"] == Decimal("30.00")
    assert calculation["direction"] == "PAY"



def test_mcp_query_tool_is_available_only_for_existing_trade_stage():
    from rules.investigation_policy import is_tool_allowed

    assert is_tool_allowed("get_netting_cashflows_tool", "TRADE_FOUND") is True
    assert is_tool_allowed("get_netting_cashflows_tool", "TRADE_NOT_FOUND") is False
