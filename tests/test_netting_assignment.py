from copy import deepcopy

import pytest

from rules.netting_assignment import (
    assign_cashflow_to_netting,
    create_cancellation_reversal,
)
from rules.netting_rules import GROSS, NET


def cashflow():
    return {
        "cashflow_id": "CF001",
        "client_id": "IBM",
        "trading_account_id": "ACC001",
        "currency": "USD",
        "product": "FX_SPOT",
        "value_date": "2026-01-15",
        "amount": "100.00",
        "direction": "PAY",
        "cashflow_event": "NEW",
        "cashflow_status": "NEW",
        "additional_metadata": {"source": "TRADE_CAPTURE"},
    }


def rule(
    rule_id="NR001",
    master_account="IBM_MASTER",
    created="2026-01-01T09:00:00Z",
    criteria=None,
    group_by_fields=None,
):
    return {
        "netting_rule_id": rule_id,
        "start_date": "2026-01-01",
        "end_date": "2026-12-31",
        "criteria": criteria or [],
        "master_account": master_account,
        "group_by_fields": (
            ["currency", "value_date"]
            if group_by_fields is None
            else group_by_fields
        ),
        "creation_timestamp": created,
    }


def test_matching_rule_assigns_netting_identity_and_persists_it():
    incoming = cashflow()
    selected_rule = rule()

    result = assign_cashflow_to_netting(incoming, [selected_rule])

    assert result["settlement_mode"] == NET
    assert result["netting_assignment"] == {
        "netting_key": "IBM|IBM_MASTER|USD|2026-01-15",
        "netting_rule_id": "NR001",
        "linkage_id": r"IBM\|IBM_MASTER\|USD\|2026-01-15|NR001",
    }
    assert result["netting_cashflow_record"]["netting_key"] == (
        "IBM|IBM_MASTER|USD|2026-01-15"
    )
    assert result["netting_cashflow_record"]["netting_rule_id"] == "NR001"
    assert result["netting_cashflow_record"]["linkage_id"] == (
        r"IBM\|IBM_MASTER\|USD\|2026-01-15|NR001"
    )


def test_no_matching_rule_defaults_to_gross_without_netting_record():
    result = assign_cashflow_to_netting(
        cashflow(),
        [
            rule(
                criteria=[
                    {
                        "column_name": "currency",
                        "list_of_values": ["EUR"],
                    }
                ]
            )
        ],
    )

    assert result["settlement_mode"] == GROSS
    assert result["netting_assignment"] is None
    assert result["netting_cashflow_record"] is None
    assert result["reason"] == "NO_MATCHING_NETTING_RULE"


def test_latest_matching_rule_is_used_for_assignment():
    older = rule(
        rule_id="NR_OLD",
        created="2026-01-01T09:00:00Z",
        master_account="IBM_OLD_MASTER",
    )
    newer = rule(
        rule_id="NR_NEW",
        created="2026-01-02T09:00:00Z",
        master_account="IBM_NEW_MASTER",
    )

    result = assign_cashflow_to_netting(cashflow(), [older, newer])

    assert result["netting_rule_id"] == "NR_NEW"
    assert result["netting_cashflow_record"]["netting_rule_id"] == "NR_NEW"
    assert result["netting_cashflow_record"]["netting_key"].startswith(
        "IBM|IBM_NEW_MASTER|"
    )


def test_assignment_does_not_mutate_source_cashflow():
    incoming = cashflow()
    before = deepcopy(incoming)

    assign_cashflow_to_netting(incoming, [rule()])

    assert incoming == before
    assert "netting_key" not in incoming
    assert "netting_rule_id" not in incoming
    assert "linkage_id" not in incoming


def test_custom_group_by_fields_are_used_when_assigning():
    selected_rule = rule(
        group_by_fields=[
            "currency",
            "value_date",
            "product",
            "trading_account_id",
        ]
    )

    result = assign_cashflow_to_netting(cashflow(), [selected_rule])

    assert result["netting_assignment"]["netting_key"] == (
        "IBM|IBM_MASTER|USD|2026-01-15|FX_SPOT|ACC001"
    )


def test_cancellation_reversal_copies_entire_row_and_changes_status_only():
    original = cashflow()
    original.update(
        {
            "netting_key": "IBM_OLD_MASTER|USD|2026-01-15",
            "netting_rule_id": "NR_OLD",
            "linkage_id": r"IBM_OLD_MASTER\|USD\|2026-01-15|NR_OLD",
        }
    )
    before = deepcopy(original)

    reversal = create_cancellation_reversal(original)

    expected = deepcopy(before)
    expected["cashflow_status"] = "CANCELLED"

    assert reversal == expected
    assert original == before


def test_cancellation_reversal_preserves_old_assignment_even_if_rules_change():
    original = cashflow()
    original.update(
        {
            "netting_key": "IBM_OLD_MASTER|USD|2026-01-15",
            "netting_rule_id": "NR_OLD",
            "linkage_id": r"IBM_OLD_MASTER\|USD\|2026-01-15|NR_OLD",
        }
    )

    # Current metadata now points to a different master account and rule.
    current_rule = rule(
        rule_id="NR_NEW",
        master_account="IBM_NEW_MASTER",
    )
    assert current_rule["netting_rule_id"] != original["netting_rule_id"]

    reversal = create_cancellation_reversal(original)

    assert reversal["cashflow_status"] == "CANCELLED"
    assert reversal["netting_key"] == original["netting_key"]
    assert reversal["netting_rule_id"] == original["netting_rule_id"]
    assert reversal["linkage_id"] == original["linkage_id"]


def test_reversal_is_a_deep_copy():
    original = cashflow()
    original.update(
        {
            "netting_key": "IBM|IBM_MASTER|USD|2026-01-15",
            "netting_rule_id": "NR001",
            "linkage_id": r"IBM\|IBM_MASTER\|USD\|2026-01-15|NR001",
        }
    )

    reversal = create_cancellation_reversal(original)
    reversal["additional_metadata"]["source"] = "CHANGED"

    assert original["additional_metadata"]["source"] == "TRADE_CAPTURE"


def test_already_cancelled_record_cannot_be_reversed_again():
    original = cashflow()
    original.update(
        {
            "netting_key": "IBM|IBM_MASTER|USD|2026-01-15",
            "netting_rule_id": "NR001",
            "linkage_id": r"IBM\|IBM_MASTER\|USD\|2026-01-15|NR001",
            "cashflow_status": "CANCELLED",
        }
    )

    with pytest.raises(ValueError, match="Only a NEW"):
        create_cancellation_reversal(original)


def test_reversal_requires_persisted_netting_identity():
    original = cashflow()

    with pytest.raises(ValueError, match="netting_key"):
        create_cancellation_reversal(original)


def test_assignment_rejects_non_mapping_cashflow():
    with pytest.raises(TypeError, match="cashflow"):
        assign_cashflow_to_netting("not-a-cashflow", [rule()])


def test_reversal_rejects_non_mapping_record():
    with pytest.raises(TypeError, match="original_netting_record"):
        create_cancellation_reversal("not-a-record")
