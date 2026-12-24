from decimal import Decimal

import pytest

from rules.netting_calculator import calculate_net_cashflow
from rules.netting_key import generate_netting_identity, generate_netting_key
from rules.ndf_rules import (
    generate_ndf_create_cashflows,
    generate_ndf_fixing_cashflows,
)


def create_cashflows():
    return generate_ndf_create_cashflows(
        trade_id="NDF001",
        child_trade_id="NDF001-CRE",
        client_id="IBM",
        trading_account_id="FUND_A",
        fixing_date="2026-01-15",
        value_date="2026-01-19",
        deliverable_currency="USD",
        non_deliverable_currency="INR",
        cashflows=[
            {
                "cashflow_id": "NDF001-CRE-USD",
                "currency": "USD",
                "amount": "1000.00",
                "direction": "PAY",
            },
            {
                "cashflow_id": "NDF001-CRE-INR",
                "currency": "INR",
                "amount": "83000.00",
                "direction": "RECEIVE",
            },
        ],
    )


def test_create_generates_exactly_two_currency_cashflows():
    rows = create_cashflows()

    assert len(rows) == 2
    assert {row["currency"] for row in rows} == {"USD", "INR"}
    assert all(row["ndf_event"] == "CRE" for row in rows)
    assert all(row["cashflow_event"] == "NEW" for row in rows)
    assert all(row["cashflow_status"] == "NEW" for row in rows)
    assert all(row["product"] == "NDF" for row in rows)


def test_create_preserves_supplied_amounts_directions_and_dates():
    rows = {row["currency"]: row for row in create_cashflows()}

    assert rows["USD"]["amount"] == "1000.00"
    assert rows["USD"]["direction"] == "PAY"
    assert rows["INR"]["amount"] == "83000.00"
    assert rows["INR"]["direction"] == "RECEIVE"
    assert rows["USD"]["fixing_date"] == "2026-01-15"
    assert rows["USD"]["value_date"] == "2026-01-19"


def test_fixing_generates_two_rows_with_opposite_directions():
    create_rows = create_cashflows()
    fixing_rows = generate_ndf_fixing_cashflows(
        create_rows,
        child_trade_id="NDF001-FXN",
        fixing_amounts=[
            {"cashflow_id": "NDF001-FXN-USD", "currency": "USD", "amount": "950.00"},
            {"cashflow_id": "NDF001-FXN-INR", "currency": "INR", "amount": "83000.00"},
        ],
    )

    create_by_ccy = {row["currency"]: row for row in create_rows}
    fixing_by_ccy = {row["currency"]: row for row in fixing_rows}

    assert len(fixing_rows) == 2
    assert all(row["ndf_event"] == "FXN" for row in fixing_rows)
    assert all(row["cashflow_event"] == "NEW" for row in fixing_rows)
    for currency in ("USD", "INR"):
        assert fixing_by_ccy[currency]["direction"] != create_by_ccy[currency]["direction"]
        assert fixing_by_ccy[currency]["child_trade_id"] == "NDF001-FXN"
        assert fixing_by_ccy[currency]["source_cashflow_id"] == (
            create_by_ccy[currency]["cashflow_id"]
        )


def test_fixing_uses_middle_office_deliverable_amount_without_calculation():
    rows = generate_ndf_fixing_cashflows(
        create_cashflows(),
        "NDF001-FXN",
        [
            {"cashflow_id": "FXN-USD", "currency": "USD", "amount": "947.125"},
            {"cashflow_id": "FXN-INR", "currency": "INR", "amount": "83000.00"},
        ],
    )

    usd = next(row for row in rows if row["currency"] == "USD")
    assert usd["amount"] == "947.125"
    assert Decimal(usd["amount"]) == Decimal("947.125")


def test_non_deliverable_fixing_amount_must_offset_create_amount():
    with pytest.raises(ValueError, match="Non-deliverable currency"):
        generate_ndf_fixing_cashflows(
            create_cashflows(),
            "NDF001-FXN",
            [
                {"cashflow_id": "FXN-USD", "currency": "USD", "amount": "950"},
                {"cashflow_id": "FXN-INR", "currency": "INR", "amount": "82999"},
            ],
        )


def test_fixing_and_value_date_order_is_validated():
    with pytest.raises(ValueError, match="fixing_date"):
        generate_ndf_create_cashflows(
            "NDF001", "NDF001-CRE", "IBM", "FUND_A",
            "2026-01-20", "2026-01-19", "USD", "INR",
            [
                {"cashflow_id": "C1", "currency": "USD", "amount": "1", "direction": "PAY"},
                {"cashflow_id": "C2", "currency": "INR", "amount": "1", "direction": "RECEIVE"},
            ],
        )


def test_create_rejects_missing_or_duplicate_currency_leg():
    arguments = {
        "trade_id": "NDF001",
        "child_trade_id": "NDF001-CRE",
        "client_id": "IBM",
        "trading_account_id": "FUND_A",
        "fixing_date": "2026-01-15",
        "value_date": "2026-01-19",
        "deliverable_currency": "USD",
        "non_deliverable_currency": "INR",
    }
    with pytest.raises(ValueError, match="one cashflow for each"):
        generate_ndf_create_cashflows(
            **arguments,
            cashflows=[
                {"cashflow_id": "C1", "currency": "USD", "amount": "1", "direction": "PAY"},
                {"cashflow_id": "C2", "currency": "USD", "amount": "1", "direction": "RECEIVE"},
            ],
        )


def test_create_rejects_invalid_direction_or_negative_amount():
    base = {
        "trade_id": "NDF001",
        "child_trade_id": "NDF001-CRE",
        "client_id": "IBM",
        "trading_account_id": "FUND_A",
        "fixing_date": "2026-01-15",
        "value_date": "2026-01-19",
        "deliverable_currency": "USD",
        "non_deliverable_currency": "INR",
    }
    legs = [
        {"cashflow_id": "C1", "currency": "USD", "amount": "-1", "direction": "PAY"},
        {"cashflow_id": "C2", "currency": "INR", "amount": "1", "direction": "RECEIVE"},
    ]
    with pytest.raises(ValueError, match="non-negative"):
        generate_ndf_create_cashflows(**base, cashflows=legs)

    legs[0]["amount"] = "1"
    legs[0]["direction"] = "UNKNOWN"
    with pytest.raises(ValueError, match="direction"):
        generate_ndf_create_cashflows(**base, cashflows=legs)


def test_create_and_fixing_net_as_one_trade_not_two_child_trades():
    create_rows = create_cashflows()
    fixing_rows = generate_ndf_fixing_cashflows(
        create_rows,
        "NDF001-FXN",
        [
            {"cashflow_id": "FXN-USD", "currency": "USD", "amount": "950.00"},
            {"cashflow_id": "FXN-INR", "currency": "INR", "amount": "83000.00"},
        ],
    )

    rule = {
        "netting_rule_id": "NR_NDF",
        "master_account": "IBM_MASTER",
        "group_by_fields": ["currency", "value_date"],
    }
    all_rows = create_rows + fixing_rows

    for row in all_rows:
        identity = generate_netting_identity(row, rule)
        row.update(identity)

    usd_key = generate_netting_key(create_rows[0], rule)
    inr_key = generate_netting_key(create_rows[1], rule)

    assert create_rows[0]["child_trade_id"] != fixing_rows[0]["child_trade_id"]
    assert create_rows[0]["netting_key"] == fixing_rows[0]["netting_key"]
    assert create_rows[1]["netting_key"] == fixing_rows[1]["netting_key"]

    usd_net = calculate_net_cashflow(all_rows, usd_key, "NR_NDF")
    inr_net = calculate_net_cashflow(all_rows, inr_key, "NR_NDF")

    assert usd_net["amount"] == Decimal("50.00")
    assert usd_net["direction"] == "PAY"
    assert inr_net["amount"] == Decimal("0")
