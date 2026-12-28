from data.netting_database import NettingDatabase
from rules.ndf_processing import persist_ndf_cashflows
from rules.ndf_rules import (
    generate_ndf_create_cashflows,
    generate_ndf_fixing_cashflows,
)
from rules.netting_key import generate_netting_identity
from tools.ndf_tools import get_missing_ndf_fixing_break


def create_rows():
    return generate_ndf_create_cashflows(
        trade_id="NDF_BREAK_01",
        child_trade_id="NDF_BREAK_01-CRE",
        client_id="IBM",
        trading_account_id="FUND_A",
        fixing_date="2026-03-10",
        value_date="2026-03-12",
        deliverable_currency="USD",
        non_deliverable_currency="INR",
        cashflows=[
            {
                "cashflow_id": "NDF_BREAK_01-CRE-USD",
                "currency": "USD",
                "amount": "1000.00",
                "direction": "PAY",
            },
            {
                "cashflow_id": "NDF_BREAK_01-CRE-INR",
                "currency": "INR",
                "amount": "83000.00",
                "direction": "RECEIVE",
            },
        ],
    )


def make_rule():
    return {
        "netting_rule_id": "NR_NDF_BREAK",
        "master_account": "IBM_MASTER",
        "group_by_fields": ["currency", "value_date"],
    }


def persist_create_and_fixing(database):
    created = create_rows()
    persist_ndf_cashflows(database, created, make_rule())
    fixed = generate_ndf_fixing_cashflows(
        created,
        "NDF_BREAK_01-FXN",
        [
            {
                "cashflow_id": "NDF_BREAK_01-FXN-USD",
                "currency": "USD",
                "amount": "950.00",
            },
            {
                "cashflow_id": "NDF_BREAK_01-FXN-INR",
                "currency": "INR",
                "amount": "83000.00",
            },
        ],
    )
    persist_ndf_cashflows(database, fixed, make_rule())


def test_no_break_on_fixing_date():
    database = NettingDatabase()
    try:
        persist_ndf_cashflows(database, create_rows(), make_rule())
        result = get_missing_ndf_fixing_break(
            "NDF_BREAK_01", "2026-03-10", database
        )
        assert result["break_found"] is False
        assert result["reason"] == "FIXING_DATE_NOT_PASSED"
        assert result["break"] is None
    finally:
        database.close()


def test_missing_fixing_break_is_raised_on_next_calendar_day():
    database = NettingDatabase()
    try:
        persist_ndf_cashflows(database, create_rows(), make_rule())
        result = get_missing_ndf_fixing_break(
            "NDF_BREAK_01", "2026-03-11", database
        )

        assert result["break_found"] is True
        assert result["reason"] == "FIXING_LEG_MISSING"
        assert result["break"] == {
            "break_code": "MISSING_FIXING_LEG",
            "description": "Missing fixing leg",
            "status": "OPEN",
            "owner": "OPERATIONS",
            "trade_id": "NDF_BREAK_01",
            "fixing_date": "2026-03-10",
            "detected_date": "2026-03-11",
            "missing_currencies": ["INR", "USD"],
            "action": "Contact Middle Office (MO) to obtain and process the NDF fixing.",
        }
    finally:
        database.close()


def test_no_break_when_both_fixing_currency_legs_are_persisted():
    database = NettingDatabase()
    try:
        persist_create_and_fixing(database)
        result = get_missing_ndf_fixing_break(
            "NDF_BREAK_01", "2026-03-11", database
        )
        assert result["break_found"] is False
        assert result["reason"] == "FIXING_RECEIVED"
    finally:
        database.close()


def test_break_lists_only_missing_currency_when_fixing_is_incomplete():
    database = NettingDatabase()
    try:
        created = create_rows()
        persist_ndf_cashflows(database, created, make_rule())
        fixed = generate_ndf_fixing_cashflows(
            created,
            "NDF_BREAK_01-FXN",
            [
                {
                    "cashflow_id": "NDF_BREAK_01-FXN-USD",
                    "currency": "USD",
                    "amount": "950.00",
                },
                {
                    "cashflow_id": "NDF_BREAK_01-FXN-INR",
                    "currency": "INR",
                    "amount": "83000.00",
                },
            ],
        )
        partial_fxn_row = dict(fixed[0])
        partial_fxn_row.update(
            generate_netting_identity(partial_fxn_row, make_rule())
        )
        database.insert_cashflow_records([partial_fxn_row])
        result = get_missing_ndf_fixing_break(
            "NDF_BREAK_01", "2026-03-11", database
        )
        assert result["break_found"] is True
        assert result["break"]["missing_currencies"] == ["INR"]
    finally:
        database.close()


def test_cancelled_fixing_cashflow_does_not_count_as_received():
    database = NettingDatabase()
    try:
        persist_create_and_fixing(database)
        fixing_rows = database.query_ndf_cashflows("NDF_BREAK_01")
        fxn_usd = next(row for row in fixing_rows if row["ndf_event"] == "FXN" and row["currency"] == "USD")
        cancelled = dict(fxn_usd)
        cancelled["cashflow_status"] = "CANCELLED"
        database.insert_cashflow_records([cancelled])

        result = get_missing_ndf_fixing_break(
            "NDF_BREAK_01", "2026-03-11", database
        )
        assert result["break_found"] is True
        assert result["break"]["missing_currencies"] == ["USD"]
    finally:
        database.close()


def test_unknown_trade_has_no_ndf_break():
    database = NettingDatabase()
    try:
        result = get_missing_ndf_fixing_break(
            "UNKNOWN", "2026-03-11", database
        )
        assert result["break_found"] is False
        assert result["reason"] == "NO_NDF_CREATE_RECORDS"
    finally:
        database.close()



def test_database_query_returns_both_child_trades_for_parent_trade():
    database = NettingDatabase()
    try:
        persist_create_and_fixing(database)
        rows = database.query_ndf_cashflows("NDF_BREAK_01")

        assert len(rows) == 4
        assert {row["child_trade_id"] for row in rows} == {
            "NDF_BREAK_01-CRE",
            "NDF_BREAK_01-FXN",
        }
        assert {row["ndf_event"] for row in rows} == {"CRE", "FXN"}
    finally:
        database.close()


def test_missing_fixing_tool_is_allowed_only_for_existing_trades():
    from rules.investigation_policy import is_tool_allowed

    assert is_tool_allowed(
        "check_missing_ndf_fixing_break_tool", "TRADE_FOUND"
    ) is True
    assert is_tool_allowed(
        "check_missing_ndf_fixing_break_tool", "TRADE_NOT_FOUND"
    ) is False


def test_break_remains_detectable_when_check_runs_later_than_next_day():
    database = NettingDatabase()
    try:
        persist_ndf_cashflows(database, create_rows(), make_rule())
        result = get_missing_ndf_fixing_break(
            "NDF_BREAK_01", "2026-03-14", database
        )

        assert result["break_found"] is True
        assert result["break"]["detected_date"] == "2026-03-14"
        assert result["break"]["fixing_date"] == "2026-03-10"
    finally:
        database.close()
