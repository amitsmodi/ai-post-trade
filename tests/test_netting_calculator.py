from decimal import Decimal

import pytest

from rules.netting_calculator import (
    aggregate_netting_buckets,
    calculate_net_cashflow,
)


NETTING_KEY = "IBM_MASTER|USD|2026-01-15"
RULE_ID = "NR001"


def record(
    cashflow_id="CF001",
    amount="100.00",
    direction="PAY",
    event="NEW",
    status="NEW",
    netting_key=NETTING_KEY,
    netting_rule_id=RULE_ID,
):
    return {
        "cashflow_id": cashflow_id,
        "amount": amount,
        "currency": "USD",
        "direction": direction,
        "value_date": "2026-01-15",
        "cashflow_event": event,
        "cashflow_status": status,
        "netting_key": netting_key,
        "netting_rule_id": netting_rule_id,
        "linkage_id": f"{netting_key}|{netting_rule_id}",
    }


def test_pay_and_receive_cashflows_are_offset():
    records = [
        record("CF001", "100", "PAY"),
        record("CF002", "40", "PAY"),
        record("CF003", "70", "RECEIVE"),
    ]

    result = calculate_net_cashflow(records, NETTING_KEY, RULE_ID)

    assert result["pay_total"] == Decimal("140")
    assert result["receive_total"] == Decimal("70")
    assert result["amount"] == Decimal("70")
    assert result["direction"] == "PAY"
    assert result["zero_amount"] is False


def test_receive_exceeds_pay_and_generates_receive_net():
    records = [
        record("CF001", "50", "PAY"),
        record("CF002", "125", "RECEIVE"),
    ]

    result = calculate_net_cashflow(records, NETTING_KEY, RULE_ID)

    assert result["pay_total"] == Decimal("50")
    assert result["receive_total"] == Decimal("125")
    assert result["amount"] == Decimal("75")
    assert result["direction"] == "RECEIVE"


def test_amendment_reverses_original_and_adds_amended_amount():
    records = [
        record("CF001", "100", "PAY", "NEW", "NEW"),
        record("CF001", "100", "PAY", "NEW", "CANCELLED"),
        record("CF001", "120", "PAY", "AMEND", "NEW"),
    ]

    result = calculate_net_cashflow(records, NETTING_KEY, RULE_ID)

    assert result["pay_total"] == Decimal("120")
    assert result["receive_total"] == Decimal("0")
    assert result["amount"] == Decimal("120")
    assert result["direction"] == "PAY"


def test_cancelled_amendment_record_reverses_amended_contribution():
    records = [
        record("CF001", "100", "PAY", "NEW", "NEW"),
        record("CF001", "100", "PAY", "NEW", "CANCELLED"),
        record("CF001", "120", "PAY", "AMEND", "NEW"),
        record("CF001", "120", "PAY", "AMEND", "CANCELLED"),
        record("CF001", "120", "PAY", "DELETE", "NEW"),
    ]

    result = calculate_net_cashflow(records, NETTING_KEY, RULE_ID)

    assert result["pay_total"] == Decimal("0")
    assert result["receive_total"] == Decimal("0")
    assert result["amount"] == Decimal("0")
    assert result["direction"] == "PAY"
    assert result["zero_amount"] is True


def test_amendment_can_change_direction():
    records = [
        record("CF001", "100", "PAY", "NEW", "NEW"),
        record("CF001", "100", "PAY", "NEW", "CANCELLED"),
        record("CF001", "120", "RECEIVE", "AMEND", "NEW"),
    ]

    result = calculate_net_cashflow(records, NETTING_KEY, RULE_ID)

    assert result["pay_total"] == Decimal("0")
    assert result["receive_total"] == Decimal("120")
    assert result["amount"] == Decimal("120")
    assert result["direction"] == "RECEIVE"


def test_zero_amount_direction_can_be_preserved_from_previous_version():
    records = [
        record("CF001", "100", "PAY"),
        record("CF002", "100", "RECEIVE"),
    ]

    pay_result = calculate_net_cashflow(
        records, NETTING_KEY, RULE_ID, zero_amount_direction="PAY"
    )
    receive_result = calculate_net_cashflow(
        records, NETTING_KEY, RULE_ID, zero_amount_direction="RECEIVE"
    )

    assert pay_result["amount"] == Decimal("0")
    assert pay_result["direction"] == "PAY"
    assert receive_result["amount"] == Decimal("0")
    assert receive_result["direction"] == "RECEIVE"


def test_delete_rows_do_not_contribute():
    records = [
        record("CF001", "100", "PAY", "DELETE", "NEW"),
        record("CF002", "200", "RECEIVE", "DELETE", "CANCELLED"),
    ]

    result = calculate_net_cashflow(records, NETTING_KEY, RULE_ID)

    assert result["pay_total"] == Decimal("0")
    assert result["receive_total"] == Decimal("0")
    assert result["amount"] == Decimal("0")


def test_records_from_other_netting_key_or_rule_are_not_included():
    records = [
        record("CF001", "100", "PAY"),
        record(
            "CF002",
            "900",
            "RECEIVE",
            netting_key="OTHER_KEY",
        ),
        record(
            "CF003",
            "800",
            "RECEIVE",
            netting_rule_id="NR_OTHER",
        ),
    ]

    result = calculate_net_cashflow(records, NETTING_KEY, RULE_ID)

    assert result["pay_total"] == Decimal("100")
    assert result["receive_total"] == Decimal("0")
    assert result["cashflow_record_count"] == 1


def test_aggregation_groups_by_direction_event_and_status():
    records = [
        record("CF001", "100", "PAY", "NEW", "NEW"),
        record("CF002", "25", "PAY", "NEW", "NEW"),
        record("CF003", "10", "PAY", "NEW", "CANCELLED"),
        record("CF004", "70", "RECEIVE", "AMEND", "NEW"),
    ]

    buckets = aggregate_netting_buckets(records, NETTING_KEY, RULE_ID)

    assert buckets[("PAY", "NEW", "NEW")] == Decimal("125")
    assert buckets[("PAY", "NEW", "CANCELLED")] == Decimal("10")
    assert buckets[("RECEIVE", "AMEND", "NEW")] == Decimal("70")
    assert len(buckets) == 3


def test_all_twelve_theoretical_buckets_are_supported():
    records = []
    for direction in ("PAY", "RECEIVE"):
        for event in ("NEW", "AMEND", "DELETE"):
            for status in ("NEW", "CANCELLED"):
                records.append(
                    record(
                        cashflow_id=f"{direction}_{event}_{status}",
                        amount="1",
                        direction=direction,
                        event=event,
                        status=status,
                    )
                )

    buckets = aggregate_netting_buckets(records, NETTING_KEY, RULE_ID)
    result = calculate_net_cashflow(records, NETTING_KEY, RULE_ID)

    assert len(buckets) == 12
    assert result["aggregation_bucket_count"] == 12
    # NEW and AMEND additions are offset by their cancellation buckets.
    # DELETE buckets contribute nothing.
    assert result["amount"] == Decimal("0")


def test_aggregation_uses_decimal_precision():
    records = [
        record("CF001", "0.10", "PAY"),
        record("CF002", "0.20", "PAY"),
        record("CF003", "0.25", "RECEIVE"),
    ]

    result = calculate_net_cashflow(records, NETTING_KEY, RULE_ID)

    assert result["pay_total"] == Decimal("0.30")
    assert result["receive_total"] == Decimal("0.25")
    assert result["amount"] == Decimal("0.05")


def test_cashflow_event_and_status_are_case_insensitive():
    records = [
        record("CF001", "100", "pay", "new", "new"),
        record("CF002", "40", "receive", "NEW", "NEW"),
    ]

    result = calculate_net_cashflow(records, NETTING_KEY, RULE_ID)

    assert result["amount"] == Decimal("60")
    assert result["direction"] == "PAY"


def test_negative_amount_is_rejected():
    records = [record("CF001", "-10", "PAY")]

    with pytest.raises(ValueError, match="unsigned"):
        calculate_net_cashflow(records, NETTING_KEY, RULE_ID)


def test_invalid_direction_is_rejected():
    records = [record("CF001", "10", "IN")]

    with pytest.raises(ValueError, match="direction"):
        calculate_net_cashflow(records, NETTING_KEY, RULE_ID)


def test_invalid_event_or_status_is_rejected():
    with pytest.raises(ValueError, match="cashflow_event"):
        calculate_net_cashflow(
            [record("CF001", "10", "PAY", "CANCEL")],
            NETTING_KEY,
            RULE_ID,
        )

    with pytest.raises(ValueError, match="cashflow_status"):
        calculate_net_cashflow(
            [record("CF001", "10", "PAY", "NEW", "PENDING")],
            NETTING_KEY,
            RULE_ID,
        )


def test_reversal_exceeding_contributions_fails_closed():
    records = [
        record("CF001", "100", "PAY", "NEW", "NEW"),
        record("CF001", "120", "PAY", "NEW", "CANCELLED"),
    ]

    with pytest.raises(ValueError, match="ledger is inconsistent"):
        calculate_net_cashflow(records, NETTING_KEY, RULE_ID)


def test_no_matching_records_is_an_error_not_a_zero_net():
    records = [
        record("CF001", "100", "PAY", netting_key="OTHER_KEY"),
    ]

    with pytest.raises(ValueError, match="No cashflow records found"):
        calculate_net_cashflow(records, NETTING_KEY, RULE_ID)


def test_zero_direction_must_be_pay_or_receive():
    records = [
        record("CF001", "100", "PAY"),
        record("CF002", "100", "RECEIVE"),
    ]

    with pytest.raises(ValueError, match="zero_amount_direction"):
        calculate_net_cashflow(
            records,
            NETTING_KEY,
            RULE_ID,
            zero_amount_direction="NONE",
        )


def test_result_contains_audit_bucket_details():
    records = [
        record("CF001", "100", "PAY", "NEW", "NEW"),
        record("CF001", "100", "PAY", "NEW", "CANCELLED"),
        record("CF001", "120", "PAY", "AMEND", "NEW"),
    ]

    result = calculate_net_cashflow(records, NETTING_KEY, RULE_ID)

    assert result["netting_key"] == NETTING_KEY
    assert result["netting_rule_id"] == RULE_ID
    assert result["cashflow_record_count"] == 3
    assert result["aggregation_bucket_count"] == 3
    assert len(result["bucket_details"]) == 3
    assert {
        (item["direction"], item["cashflow_event"], item["cashflow_status"])
        for item in result["bucket_details"]
    } == {
        ("PAY", "NEW", "NEW"),
        ("PAY", "NEW", "CANCELLED"),
        ("PAY", "AMEND", "NEW"),
    }



def test_cancelled_record_preserves_original_netting_assignment():
    # The original cashflow was assigned to the old rule/key when it arrived.
    original = record(
        "CF001",
        "100",
        "PAY",
        "NEW",
        "NEW",
        netting_key="OLD_MASTER|USD|2026-01-15",
        netting_rule_id="NR_OLD",
    )

    # Cancellation processing copies the entire persisted row and changes
    # only cashflow_status. It must not re-evaluate current rule metadata.
    cancelled = original.copy()
    cancelled["cashflow_status"] = "CANCELLED"

    assert {
        key: value
        for key, value in cancelled.items()
        if key != "cashflow_status"
    } == {
        key: value
        for key, value in original.items()
        if key != "cashflow_status"
    }

    # A new amended version can be evaluated against current metadata and
    # assigned to a different netting identity.
    amended = record(
        "CF001",
        "120",
        "PAY",
        "AMEND",
        "NEW",
        netting_key="NEW_MASTER|USD|2026-01-15",
        netting_rule_id="NR_NEW",
    )

    old_net = calculate_net_cashflow(
        [original, cancelled, amended],
        "OLD_MASTER|USD|2026-01-15",
        "NR_OLD",
    )
    new_net = calculate_net_cashflow(
        [original, cancelled, amended],
        "NEW_MASTER|USD|2026-01-15",
        "NR_NEW",
    )

    assert old_net["amount"] == Decimal("0")
    assert old_net["pay_total"] == Decimal("0")
    assert new_net["amount"] == Decimal("120")
    assert new_net["direction"] == "PAY"
