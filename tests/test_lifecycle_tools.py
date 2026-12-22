from tools.lifecycle_tools import get_lifecycle_investigation_data
from tools.trade_tools import get_cashflows, get_events, get_settlement, get_trade


def test_post_settlement_amendment_delta_and_incomplete_synthetic_cancel():
    result = get_lifecycle_investigation_data("FXLIFE001")

    assert result["found"] is True
    assert result["amendment_analyses"][0]["settlement_action"] == "CREATE_DELTA_SETTLEMENT"
    assert result["amendment_analyses"][0]["delta_amount"] == "20.00"
    assert result["amendment_analyses"][0]["delta_direction"] == "INCREASE"
    assert result["synthetic_cancellation"]["amount"] == "120.00"
    assert result["cancellation_analysis"]["classification"] == "CANCELLATION_INCOMPLETE"
    assert result["cancellation_analysis"]["synthetic_state"] == "EXCEPTION"
    assert result["cancellation_analysis"]["synthetic_state_consistent"] is False
    assert result["cancellation_analysis"]["outstanding_settlement_ids"] == ["ST002"]
    assert result["cancellation_analysis"]["counts_as_financial_settlement"] is False
    assert len(result["financial_settlements"]) == 2


def test_terminated_synthetic_cancel_does_not_read_underlying_records():
    result = get_lifecycle_investigation_data("FXLIFE002")

    assert result["cancellation_analysis"]["classification"] == "CANCELLATION_COMPLETE"
    assert result["cancellation_analysis"]["synthetic_state_consistent"] is True
    assert result["cancellation_analysis"]["underlying_check_required"] is False
    assert result["cancellation_analysis"]["underlying_settlements_checked"] == 0


def test_pre_settlement_amendment_uses_replacement_flow_not_delta():
    result = get_lifecycle_investigation_data("FXLIFE003")

    assert result["amendment_analyses"][0]["settlement_action"] == "CREATE_NEW_STYLE_SETTLEMENT"
    assert result["amendment_analyses"][0]["amount_change"] == "20.00"
    assert "delta_amount" not in result["amendment_analyses"][0]
    assert result["amendment_analyses"][0]["cashflow_action"] == "APPLY_AMENDMENT_LIFECYCLE"
    assert len(result["cashflows"]) == 1
    assert result["cashflows"][0]["amount"] == "120.00"
    assert len(result["financial_settlements"]) == 1


def test_pre_settlement_direct_cancel_has_no_synthetic_record():
    result = get_lifecycle_investigation_data("FXLIFE004")

    assert result["synthetic_cancellation"] is None
    assert result["cancellation_analysis"]["classification"] == "CANCELLATION_COMPLETE"
    assert result["cancellation_analysis"]["cancellation_type"] == "DIRECT"


def test_lifecycle_cases_are_available_through_existing_trade_tools():
    assert get_trade("FXLIFE001")["status"] == "CANCELLED"
    assert [event["event_type"] for event in get_events("FXLIFE001")] == [
        "NEW", "AMEND", "CANCEL"
    ]
    assert len(get_cashflows("FXLIFE001")) == 2
    grouped = get_settlement("FXLIFE001")
    flattened = [
        settlement
        for group in grouped
        for settlement in group["settlements"]
    ]
    assert len(flattened) == 2
    assert all(item.get("isSynthetic") is not True for item in flattened)
