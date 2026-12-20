from rules.settlement_rules import compare_ui_settlement_state

result = compare_ui_settlement_state(
    "EXCEPTION",
    "RISK_CHECK_FAILED"
)

print(result)

result = compare_ui_settlement_state(
    "RISK_CHECK_FAILED",
    "RISK_CHECK_FAILED"
)

print(result)

result = compare_ui_settlement_state(
    None,
    None
)

print(result)