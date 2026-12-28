from datetime import date, datetime, timezone

import pytest

from rules.netting_rules import (
    GROSS,
    NET,
    criterion_matches,
    netting_rule_matches,
    select_netting_rule,
)


@pytest.fixture
def cashflow():
    return {
        "cashflow_id": "CF001",
        "client_id": "IBM",
        "trading_account_id": "ACC001",
        "product": "FX_SPOT",
        "currency": "USD",
        "currency_pair": "USD/EUR",
        "trade_id": "TRD001",
        "value_date": "2026-01-15",
    }


def make_rule(
    rule_id="NR001",
    created="2026-01-01T09:00:00Z",
    criteria=None,
    start="2026-01-01",
    end="2026-12-31",
):
    return {
        "netting_rule_id": rule_id,
        "start_date": start,
        "end_date": end,
        "criteria": [] if criteria is None else criteria,
        "master_account": "IBM_MASTER",
        "group_by_fields": ["currency", "value_date"],
        "creation_timestamp": created,
    }


def test_include_criterion_matches_any_listed_value(cashflow):
    criterion = {
        "column_name": "currency",
        "list_of_values": ["USD", "EUR"],
    }

    assert criterion_matches(cashflow, criterion) is True


def test_include_criterion_rejects_value_not_in_list(cashflow):
    criterion = {
        "column_name": "currency",
        "list_of_values": ["GBP", "EUR"],
    }

    assert criterion_matches(cashflow, criterion) is False


def test_exclude_criterion_rejects_listed_value(cashflow):
    criterion = {
        "column_name": "currency",
        "list_of_values": ["USD", "EUR"],
        "exclude": True,
    }

    assert criterion_matches(cashflow, criterion) is False


def test_exclude_criterion_accepts_value_not_in_list(cashflow):
    criterion = {
        "column_name": "currency",
        "list_of_values": ["GBP", "EUR"],
        "exclude": True,
    }

    assert criterion_matches(cashflow, criterion) is True


def test_exclude_defaults_to_false(cashflow):
    criterion = {
        "column_name": "currency",
        "list_of_values": ["USD"],
    }

    assert criterion_matches(cashflow, criterion) is True


def test_empty_values_are_unrestricted_even_for_exclusion(cashflow):
    assert criterion_matches(
        cashflow,
        {
            "column_name": "trading_account_id",
            "list_of_values": [],
            "exclude": True,
        },
    ) is True


def test_criteria_are_combined_with_and_semantics(cashflow):
    rule = make_rule(
        criteria=[
            {"column_name": "currency", "list_of_values": ["USD", "EUR"]},
            {"column_name": "product", "list_of_values": ["FX_SPOT", "FX_FORWARD"]},
            {"column_name": "trade_id", "list_of_values": ["TRD001"]},
        ]
    )

    assert netting_rule_matches(cashflow, rule) is True

    rule["criteria"][1]["list_of_values"] = ["NDF"]
    assert netting_rule_matches(cashflow, rule) is False


def test_empty_criteria_list_matches_without_additional_restrictions(cashflow):
    assert netting_rule_matches(cashflow, make_rule(criteria=[])) is True


@pytest.mark.parametrize(
    ("value_date", "expected"),
    [
        ("2026-01-01", True),   # start boundary is inclusive
        ("2026-12-31", True),   # end boundary is inclusive
        ("2025-12-31", False),
        ("2027-01-01", False),
    ],
)
def test_effective_dates_are_checked_against_value_date(
    cashflow, value_date, expected
):
    cashflow["value_date"] = value_date
    assert netting_rule_matches(cashflow, make_rule()) is expected


def test_effective_date_accepts_python_date_objects(cashflow):
    cashflow["value_date"] = date(2026, 1, 15)
    rule = make_rule(
        start=date(2026, 1, 1),
        end=date(2026, 12, 31),
    )

    assert netting_rule_matches(cashflow, rule) is True


def test_missing_value_date_does_not_match(cashflow):
    cashflow.pop("value_date")
    assert netting_rule_matches(cashflow, make_rule()) is False


def test_invalid_or_reversed_effective_dates_do_not_match(cashflow):
    invalid = make_rule(start="not-a-date")
    reversed_dates = make_rule(start="2026-12-31", end="2026-01-01")

    assert netting_rule_matches(cashflow, invalid) is False
    assert netting_rule_matches(cashflow, reversed_dates) is False


def test_missing_cashflow_field_does_not_match_nonempty_criterion(cashflow):
    rule = make_rule(
        criteria=[
            {"column_name": "unknown_field", "list_of_values": ["X"]}
        ]
    )

    assert netting_rule_matches(cashflow, rule) is False


def test_malformed_criterion_does_not_match(cashflow):
    rule = make_rule(criteria=[{"column_name": "currency", "list_of_values": "USD"}])

    assert netting_rule_matches(cashflow, rule) is False


def test_no_matching_rule_defaults_to_gross(cashflow):
    result = select_netting_rule(
        cashflow,
        [make_rule(criteria=[{"column_name": "currency", "list_of_values": ["EUR"]}])],
    )

    assert result["settlement_mode"] == GROSS
    assert result["selected_rule"] is None
    assert result["reason"] == "NO_MATCHING_NETTING_RULE"


def test_latest_created_matching_rule_takes_precedence(cashflow):
    older = make_rule(
        rule_id="NR_OLDER",
        created="2026-01-01T09:00:00Z",
        criteria=[{"column_name": "currency", "list_of_values": ["USD"]}],
    )
    newer = make_rule(
        rule_id="NR_NEWER",
        created="2026-01-02T09:00:00Z",
        criteria=[{"column_name": "product", "list_of_values": ["FX_SPOT"]}],
    )

    result = select_netting_rule(cashflow, [older, newer])

    assert result["settlement_mode"] == NET
    assert result["netting_rule_id"] == "NR_NEWER"
    assert result["matching_rule_ids"] == ["NR_NEWER", "NR_OLDER"]


def test_creation_timestamps_are_compared_as_instants(cashflow):
    older = make_rule(
        rule_id="NR_OLDER",
        created="2026-01-02T10:00:00+02:00",
    )
    newer = make_rule(
        rule_id="NR_NEWER",
        created="2026-01-02T09:30:00Z",
    )

    result = select_netting_rule(cashflow, [newer, older])

    assert result["netting_rule_id"] == "NR_NEWER"


def test_equal_latest_timestamps_fail_closed_as_ambiguous(cashflow):
    first = make_rule(rule_id="NR001", created="2026-01-02T09:00:00Z")
    second = make_rule(rule_id="NR002", created="2026-01-02T09:00:00Z")

    result = select_netting_rule(cashflow, [first, second])

    assert result["settlement_mode"] == GROSS
    assert result["selected_rule"] is None
    assert result["reason"] == "AMBIGUOUS_RULE_PRECEDENCE"
    assert result["ambiguous_rule_ids"] == ["NR001", "NR002"]


def test_rule_with_invalid_creation_timestamp_is_not_selected(cashflow):
    rule = make_rule(created="yesterday")

    result = select_netting_rule(cashflow, [rule])

    assert result["settlement_mode"] == GROSS
    assert result["reason"] == "NO_MATCHING_NETTING_RULE"


def test_rules_may_use_timezone_aware_datetime_objects(cashflow):
    rule = make_rule(
        created=datetime(2026, 1, 2, 9, 0, tzinfo=timezone.utc)
    )

    result = select_netting_rule(cashflow, [rule])

    assert result["settlement_mode"] == NET


def test_non_list_rules_input_is_rejected(cashflow):
    with pytest.raises(TypeError):
        select_netting_rule(cashflow, "not-a-list")
