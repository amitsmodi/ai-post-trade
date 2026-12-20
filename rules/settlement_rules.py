from datetime import datetime, timedelta


def investigate_settlement_state(state, execution_time=None, current_time=None):
    if state == "AWAITING_SI":
        return {
            "classification": "EXPECTED_EXCEPTION",
            "reason": "Settlement is waiting for business intervention to resolve SSI.",
            "needs_investigation": False
        }

    if state == "EXCEPTION":
        return {
            "classification": "EXCEPTION",
            "reason": "Settlement is in exception processing and requires investigation.",
            "needs_investigation": True
        }

    if state == "RISK_CHECK_FAILED":
        return {
            "classification": "EXPECTED_EXCEPTION",
            "reason": "Settlement is waiting for business intervention following a risk check failure.",
            "needs_investigation": False
        }

    if state == "READY_TO_SETTLE":
        if execution_time is None or current_time is None:
            return {
                "classification": "UNKNOWN",
                "reason": "Execution time is required.",
                "needs_investigation": True
            }

        if current_time < execution_time:
            return {
                "classification": "READY",
                "reason": "Execution time is still in the future.",
                "needs_investigation": False
            }

        if current_time <= execution_time + timedelta(minutes=30):
            return {
                "classification": "WAITING_FOR_SCHEDULER",
                "reason": "Execution time has just passed; scheduler may pick up the settlement.",
                "needs_investigation": False
            }

        return {
            "classification": "POSSIBLE_ISSUE",
            "reason": "Execution time has passed significantly.",
            "needs_investigation": True
        }

    return {
        "classification": "UNKNOWN",
        "reason": "Settlement state is not recognized.",
        "needs_investigation": True
    }


def check_settlement_state(state, execution_time=None, current_time=None):
    if execution_time:
        execution_time = datetime.fromisoformat(execution_time)
    if current_time:
        current_time = datetime.fromisoformat(current_time)

    return investigate_settlement_state(state, execution_time, current_time)


def compare_ui_settlement_state(transaction_state, ui_state):
    if not transaction_state or not ui_state:
        return {
            "ui_consistent": "NOT_CHECKED",
            "reason": "One or both settlement states are unavailable."
        }

    if transaction_state == ui_state:
        return {
            "ui_consistent": "CONSISTENT",
            "reason": "Transaction and UI settlement states match."
        }

    return {
        "ui_consistent": "INCONSISTENT",
        "reason": (
            f"Transaction state is {transaction_state}, "
            f"but UI state is {ui_state}."
        )
    }