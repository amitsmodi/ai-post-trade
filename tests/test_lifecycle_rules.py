from decimal import Decimal

import pytest

from rules.lifecycle_rules import (
    calculate_amendment_delta,
    classify_amendment,
    count_financial_settlements,
    investigate_synthetic_cancellation,
    investigate_direct_cancellation,
)


def test_amendment_after_settlement_creates_delta():
    result = classify_amendment("100.00", "120.00", "SETTLED")
    assert result["settlement_action"] == "CREATE_DELTA_SETTLEMENT"
    assert result["delta_amount"] == "20.00"
    assert result["cashflow_action"] == "APPLY_AMENDMENT_LIFECYCLE"


def test_amendment_before_settlement_uses_new_style_generation():
    result = classify_amendment("100.00", "120.00", "CREATED")
    assert result["settlement_action"] == "CREATE_NEW_STYLE_SETTLEMENT"
    assert result["cashflow_action"] == "APPLY_AMENDMENT_LIFECYCLE"


def test_amendment_delta_uses_decimal_arithmetic():
    assert calculate_amendment_delta("0.10", "0.30") == Decimal("0.20")


def test_invalid_amount_is_rejected():
    with pytest.raises(ValueError):
        calculate_amendment_delta("not-a-number", "120")


def test_synthetic_terminated_short_circuits_underlying_lookup():
    synthetic = {
        "settlement_id": "ST3",
        "amount": "120.00",
        "processing_state": "TERMINATED",
        "isSynthetic": True,
        "underlying_settlement_ids": ["ST1", "ST2"],
    }
    result = investigate_synthetic_cancellation(synthetic)
    assert result["classification"] == "CANCELLATION_COMPLETE"
    assert result["underlying_check_required"] is False
    assert result["underlying_settlements_checked"] == 0


def test_synthetic_exception_checks_all_underlying_and_finds_failure():
    synthetic = {
        "settlement_id": "ST3",
        "amount": "120.00",
        "processing_state": "EXCEPTION",
        "isSynthetic": True,
        "underlying_settlement_ids": ["ST1", "ST2"],
    }
    underlying = [
        {"settlement_id": "ST1", "processing_state": "CANCELLED"},
        {"settlement_id": "ST2", "processing_state": "EXCEPTION"},
    ]
    result = investigate_synthetic_cancellation(synthetic, underlying)
    assert result["classification"] == "CANCELLATION_INCOMPLETE"
    assert result["underlying_settlements_checked"] == 2
    assert result["outstanding_settlement_ids"] == ["ST2"]


def test_missing_underlying_record_is_outstanding():
    synthetic = {
        "settlement_id": "ST3",
        "amount": "120.00",
        "processing_state": "CREATED",
        "isSynthetic": True,
        "underlying_settlement_ids": ["ST1", "ST2"],
    }
    result = investigate_synthetic_cancellation(
        synthetic,
        [{"settlement_id": "ST1", "processing_state": "CANCELLED"}],
    )
    assert result["outstanding_settlement_ids"] == ["ST2"]


def test_synthetic_record_is_not_counted_as_financial_settlement():
    records = [
        {"settlement_id": "ST1", "isSynthetic": False},
        {"settlement_id": "ST2", "isSynthetic": False},
        {"settlement_id": "ST3", "isSynthetic": True},
    ]
    assert count_financial_settlements(records) == 2



def test_partial_settlement_uses_delta_treatment():
    result = classify_amendment("100.00", "120.00", "PARTIALLY_SETTLED")
    assert result["settlement_action"] == "CREATE_DELTA_SETTLEMENT"


def test_direct_cancellation_requires_deleted_cashflows_and_cancelled_settlements():
    result = investigate_direct_cancellation(
        cashflows=[{"cashflow_id": "CF1", "lifecycle_status": "DELETED"}],
        settlements=[{"settlement_id": "ST1", "processing_state": "CANCELLED"}],
    )
    assert result["classification"] == "CANCELLATION_COMPLETE"
    assert result["outstanding_settlement_ids"] == []


def test_direct_cancellation_reports_unfinished_settlement():
    result = investigate_direct_cancellation(
        cashflows=[{"cashflow_id": "CF1", "lifecycle_status": "DELETED"}],
        settlements=[{"settlement_id": "ST1", "processing_state": "CREATED"}],
    )
    assert result["classification"] == "CANCELLATION_INCOMPLETE"
    assert result["outstanding_settlement_ids"] == ["ST1"]
