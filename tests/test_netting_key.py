from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from rules.netting_key import (
    generate_linkage_id,
    generate_netting_identity,
    generate_netting_key,
)


@pytest.fixture
def cashflow():
    return {
        "cashflow_id": "CF001",
        "client_id": "IBM",
        "currency": "USD",
        "value_date": date(2026, 1, 15),
        "product": "FX_SPOT",
        "trading_account_id": "ACC001",
    }


@pytest.fixture
def rule():
    return {
        "netting_rule_id": "NR001",
        "master_account": "IBM_MASTER",
        "group_by_fields": ["currency", "value_date"],
    }


def test_default_group_fields_include_client_and_master_account(cashflow, rule):
    result = generate_netting_key(cashflow, rule)

    assert result == "IBM|IBM_MASTER|USD|2026-01-15"


def test_additional_group_field_changes_netting_key(cashflow, rule):
    original = generate_netting_key(cashflow, rule)
    rule["group_by_fields"].append("product")

    updated = generate_netting_key(cashflow, rule)

    assert original == "IBM|IBM_MASTER|USD|2026-01-15"
    assert updated == "IBM|IBM_MASTER|USD|2026-01-15|FX_SPOT"


def test_group_field_order_is_preserved_after_mandatory_dimensions(cashflow, rule):
    rule["group_by_fields"] = ["product", "currency", "value_date"]

    assert generate_netting_key(cashflow, rule) == (
        "IBM|IBM_MASTER|FX_SPOT|USD|2026-01-15"
    )


def test_mandatory_fields_are_not_duplicated_if_in_group_fields(cashflow, rule):
    rule["group_by_fields"] = [
        "client_id",
        "master_account",
        "currency",
        "value_date",
    ]

    assert generate_netting_key(cashflow, rule) == (
        "IBM|IBM_MASTER|USD|2026-01-15"
    )


def test_different_master_accounts_produce_different_keys(cashflow, rule):
    first = generate_netting_key(cashflow, rule)
    rule["master_account"] = "IBM_FUND_MASTER"
    second = generate_netting_key(cashflow, rule)

    assert first != second


def test_different_client_ids_always_produce_different_keys(cashflow, rule):
    first = generate_netting_key(cashflow, rule)
    cashflow["client_id"] = "ACME"
    second = generate_netting_key(cashflow, rule)

    assert first != second
    assert first.startswith("IBM|")
    assert second.startswith("ACME|")


def test_different_configured_field_values_produce_different_keys(cashflow, rule):
    first = generate_netting_key(cashflow, rule)
    cashflow["currency"] = "EUR"
    second = generate_netting_key(cashflow, rule)

    assert first != second


def test_date_datetime_decimal_and_integer_values_are_serialized(cashflow, rule):
    cashflow["value_date"] = datetime(
        2026, 1, 15, 10, 30, tzinfo=timezone.utc
    )
    cashflow["notional"] = Decimal("100.2500")
    cashflow["sequence"] = 7
    rule["group_by_fields"] = ["value_date", "notional", "sequence"]

    assert generate_netting_key(cashflow, rule) == (
        "IBM|IBM_MASTER|2026-01-15T10:30:00+00:00|100.2500|7"
    )


def test_delimiter_inside_value_is_escaped(cashflow, rule):
    cashflow["product"] = "FX|SPOT"
    rule["group_by_fields"] = ["product"]

    result = generate_netting_key(cashflow, rule)

    assert result == r"IBM|IBM_MASTER|FX\|SPOT"


def test_backslash_inside_value_is_escaped(cashflow, rule):
    cashflow["product"] = r"FX\SPOT"
    rule["group_by_fields"] = ["product"]

    result = generate_netting_key(cashflow, rule)

    assert result == r"IBM|IBM_MASTER|FX\\SPOT"


def test_custom_delimiter_is_supported(cashflow, rule):
    assert generate_netting_key(
        cashflow,
        rule,
        delimiter="~",
    ) == "IBM~IBM_MASTER~USD~2026-01-15"


def test_empty_delimiter_is_rejected(cashflow, rule):
    with pytest.raises(ValueError, match="delimiter"):
        generate_netting_key(cashflow, rule, delimiter="")


def test_missing_group_field_is_rejected(cashflow, rule):
    rule["group_by_fields"] = ["currency", "missing_field"]

    with pytest.raises(ValueError, match="missing_field"):
        generate_netting_key(cashflow, rule)


def test_none_or_empty_group_field_value_is_rejected(cashflow, rule):
    cashflow["currency"] = None
    with pytest.raises(ValueError, match="currency"):
        generate_netting_key(cashflow, rule)

    cashflow["currency"] = ""
    with pytest.raises(ValueError, match="currency"):
        generate_netting_key(cashflow, rule)


def test_missing_or_empty_client_id_is_rejected(cashflow, rule):
    cashflow.pop("client_id")
    with pytest.raises(ValueError, match="client_id"):
        generate_netting_key(cashflow, rule)

    cashflow["client_id"] = ""
    with pytest.raises(ValueError, match="client_id"):
        generate_netting_key(cashflow, rule)


def test_invalid_rule_configuration_is_rejected(cashflow, rule):
    rule["master_account"] = ""
    with pytest.raises(ValueError, match="master_account"):
        generate_netting_key(cashflow, rule)

    rule["master_account"] = "IBM_MASTER"
    rule["group_by_fields"] = []
    with pytest.raises(ValueError, match="group_by_fields"):
        generate_netting_key(cashflow, rule)


def test_duplicate_group_fields_are_rejected(cashflow, rule):
    rule["group_by_fields"] = ["currency", "currency"]

    with pytest.raises(ValueError, match="duplicate"):
        generate_netting_key(cashflow, rule)


def test_unsupported_group_field_value_type_is_rejected(cashflow, rule):
    cashflow["metadata"] = {"nested": "object"}
    rule["group_by_fields"] = ["metadata"]

    with pytest.raises(TypeError, match="metadata"):
        generate_netting_key(cashflow, rule)


def test_linkage_id_combines_netting_key_and_rule_id(cashflow, rule):
    netting_key = generate_netting_key(cashflow, rule)

    assert generate_linkage_id(netting_key, "NR001") == (
        r"IBM\|IBM_MASTER\|USD\|2026-01-15|NR001"
    )


def test_same_netting_key_under_different_rules_has_different_linkage(cashflow, rule):
    netting_key = generate_netting_key(cashflow, rule)

    first = generate_linkage_id(netting_key, "NR001")
    second = generate_linkage_id(netting_key, "NR002")

    assert first != second


def test_linkage_id_rejects_missing_parts():
    with pytest.raises(ValueError, match="netting_key"):
        generate_linkage_id("", "NR001")

    with pytest.raises(ValueError, match="netting_rule_id"):
        generate_linkage_id("IBM|IBM_MASTER|USD", "")


def test_generate_netting_identity_returns_all_identifiers(cashflow, rule):
    result = generate_netting_identity(cashflow, rule)

    assert result == {
        "netting_key": "IBM|IBM_MASTER|USD|2026-01-15",
        "netting_rule_id": "NR001",
        "linkage_id": r"IBM\|IBM_MASTER\|USD\|2026-01-15|NR001",
    }


def test_identity_requires_netting_rule_id(cashflow, rule):
    rule.pop("netting_rule_id")

    with pytest.raises(ValueError, match="netting_rule_id"):
        generate_netting_identity(cashflow, rule)


def test_master_account_is_not_taken_from_cashflow(cashflow, rule):
    cashflow["master_account"] = "INCORRECT_CASHFLOW_MASTER"

    assert generate_netting_key(cashflow, rule).startswith("IBM|IBM_MASTER|")
