from decimal import Decimal

import pytest

from data.netting_database import NettingDatabase
from rules.netting_calculator import calculate_net_cashflow
from rules.netting_event_processor import process_cashflow_event


def make_cashflow(amount="100.00", direction="PAY"):
    return {
        "cashflow_id": "CF100",
        "client_id": "IBM",
        "trading_account_id": "ACC_A",
        "amount": amount,
        "currency": "USD",
        "direction": direction,
        "value_date": "2026-01-15",
        "product": "FX_SPOT",
    }


def make_rule(rule_id="NR_OLD", master="IBM_OLD_MASTER", created="2026-01-01T09:00:00Z"):
    return {
        "netting_rule_id": rule_id,
        "start_date": "2026-01-01",
        "end_date": "2026-12-31",
        "criteria": [
            {"column_name": "client_id", "list_of_values": ["IBM"]},
            {"column_name": "trading_account_id", "list_of_values": ["ACC_A"]},
        ],
        "master_account": master,
        "group_by_fields": ["currency", "value_date"],
        "creation_timestamp": created,
    }


def query_pool(database, key, rule_id):
    return database.query_cashflows("IBM", key, rule_id)


def test_new_event_assigns_and_inserts_one_netting_record():
    database = NettingDatabase()
    try:
        result = process_cashflow_event(
            database, make_cashflow(), "NEW", [make_rule()]
        )

        assert result["event"] == "NEW"
        assert result["settlement_mode"] == "NET"
        assert result["inserted_record_count"] == 1
        identity = result["netting_assignment"]
        rows = query_pool(database, identity["netting_key"], identity["netting_rule_id"])
        assert len(rows) == 1
        assert rows[0]["cashflow_event"] == "NEW"
        assert rows[0]["cashflow_status"] == "NEW"
    finally:
        database.close()


def test_new_event_without_matching_rule_remains_gross():
    database = NettingDatabase()
    try:
        result = process_cashflow_event(database, make_cashflow(), "NEW", [])

        assert result["settlement_mode"] == "GROSS"
        assert result["inserted_record_count"] == 0
        assert result["netting_cashflow_records"] == []
    finally:
        database.close()


def test_amend_reverses_original_assignment_and_assigns_new_version():
    database = NettingDatabase()
    try:
        old_rule = make_rule()
        new_rule = make_rule(
            "NR_NEW",
            "IBM_NEW_MASTER",
            "2026-01-02T09:00:00Z",
        )

        first = process_cashflow_event(
            database, make_cashflow("100.00", "PAY"), "NEW", [old_rule]
        )
        old_identity = first["netting_assignment"]

        amended = process_cashflow_event(
            database,
            make_cashflow("120.00", "RECEIVE"),
            "AMEND",
            [old_rule, new_rule],
        )
        new_identity = amended["netting_assignment"]

        assert amended["inserted_record_count"] == 2
        assert amended["previous_netting_assignment"] == old_identity
        assert new_identity["netting_rule_id"] == "NR_NEW"
        assert new_identity["netting_key"] != old_identity["netting_key"]

        old_rows = query_pool(
            database, old_identity["netting_key"], old_identity["netting_rule_id"]
        )
        new_rows = query_pool(
            database, new_identity["netting_key"], new_identity["netting_rule_id"]
        )
        assert len(old_rows) == 2
        assert old_rows[1]["cashflow_status"] == "CANCELLED"
        assert old_rows[1]["netting_key"] == old_rows[0]["netting_key"]
        assert old_rows[1]["netting_rule_id"] == old_rows[0]["netting_rule_id"]
        assert old_rows[1]["linkage_id"] == old_rows[0]["linkage_id"]
        assert len(new_rows) == 1
        assert new_rows[0]["cashflow_event"] == "AMEND"
        assert new_rows[0]["direction"] == "RECEIVE"

        old_net = calculate_net_cashflow(
            old_rows, old_identity["netting_key"], old_identity["netting_rule_id"]
        )
        new_net = calculate_net_cashflow(
            new_rows, new_identity["netting_key"], new_identity["netting_rule_id"]
        )
        assert old_net["amount"] == Decimal("0")
        assert new_net["amount"] == Decimal("120.00")
        assert new_net["direction"] == "RECEIVE"
    finally:
        database.close()


def test_amend_to_gross_reverses_old_netting_contribution():
    database = NettingDatabase()
    try:
        first = process_cashflow_event(
            database, make_cashflow(), "NEW", [make_rule()]
        )
        identity = first["netting_assignment"]

        amended = process_cashflow_event(
            database, make_cashflow("110.00"), "AMEND", []
        )

        assert amended["settlement_mode"] == "GROSS"
        assert amended["inserted_record_count"] == 1
        rows = query_pool(database, identity["netting_key"], identity["netting_rule_id"])
        assert len(rows) == 2
        assert rows[1]["cashflow_status"] == "CANCELLED"
        assert rows[1]["netting_key"] == rows[0]["netting_key"]
        result = calculate_net_cashflow(
            rows, identity["netting_key"], identity["netting_rule_id"]
        )
        assert result["amount"] == Decimal("0")
    finally:
        database.close()


def test_delete_reverses_old_row_and_appends_zero_contribution_delete():
    database = NettingDatabase()
    try:
        first = process_cashflow_event(
            database, make_cashflow(), "NEW", [make_rule()]
        )
        identity = first["netting_assignment"]

        deleted = process_cashflow_event(
            database, make_cashflow(), "DELETE", []
        )

        assert deleted["inserted_record_count"] == 2
        rows = query_pool(database, identity["netting_key"], identity["netting_rule_id"])
        assert len(rows) == 3
        assert rows[1]["cashflow_status"] == "CANCELLED"
        assert rows[1]["cashflow_event"] == "NEW"
        assert rows[2]["cashflow_event"] == "DELETE"
        assert rows[2]["cashflow_status"] == "NEW"
        assert rows[2]["netting_key"] == rows[0]["netting_key"]
        assert rows[2]["netting_rule_id"] == rows[0]["netting_rule_id"]

        result = calculate_net_cashflow(
            rows, identity["netting_key"], identity["netting_rule_id"]
        )
        assert result["amount"] == Decimal("0")
    finally:
        database.close()


def test_delete_does_not_require_or_apply_current_netting_rules():
    database = NettingDatabase()
    try:
        first = process_cashflow_event(
            database, make_cashflow(), "NEW", [make_rule()]
        )
        identity = first["netting_assignment"]

        # Empty rules cannot change the historical assignment on DELETE.
        process_cashflow_event(database, make_cashflow(), "DELETE", [])

        rows = query_pool(database, identity["netting_key"], identity["netting_rule_id"])
        assert rows[-1]["cashflow_event"] == "DELETE"
        assert rows[-1]["netting_rule_id"] == "NR_OLD"
    finally:
        database.close()


def test_duplicate_new_is_rejected():
    database = NettingDatabase()
    try:
        process_cashflow_event(database, make_cashflow(), "NEW", [make_rule()])
        with pytest.raises(ValueError, match="Active cashflow already exists"):
            process_cashflow_event(database, make_cashflow(), "NEW", [make_rule()])
    finally:
        database.close()


@pytest.mark.parametrize("event", ["AMEND", "DELETE"])
def test_amend_or_delete_without_active_previous_version_is_rejected(event):
    database = NettingDatabase()
    try:
        with pytest.raises(ValueError, match="No active cashflow found"):
            process_cashflow_event(database, make_cashflow(), event, [make_rule()])
    finally:
        database.close()


def test_deleted_cashflow_cannot_be_amended_again():
    database = NettingDatabase()
    try:
        process_cashflow_event(database, make_cashflow(), "NEW", [make_rule()])
        process_cashflow_event(database, make_cashflow(), "DELETE", [])
        with pytest.raises(ValueError, match="No active cashflow found"):
            process_cashflow_event(
                database, make_cashflow("110.00"), "AMEND", [make_rule()]
            )
    finally:
        database.close()
