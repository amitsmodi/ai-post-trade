"""Deterministic matching and selection of FX netting rules.

A cashflow is netted only when it matches an effective netting rule.
Criteria objects are combined with AND semantics. Within one criterion,
the values list is interpreted as an OR set for inclusion, or a NOT-IN
set when exclude is true.

Date ranges are inclusive. A missing start/end bound is treated as open-ended.
Malformed rules fail closed and are not selected; the caller can then retain
the cashflow's default GROSS treatment.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Mapping


GROSS = "GROSS"
NET = "NET"


def _parse_date(value: Any) -> date | None:
    """Parse a date/datetime or an ISO-8601 YYYY-MM-DD string."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError:
            return None
    return None


def _parse_creation_timestamp(value: Any) -> datetime | None:
    """Parse an ISO timestamp and normalize it to UTC for safe comparison.

    Naive timestamps are interpreted as UTC. Production metadata should
    preferably store timezone-aware timestamps.
    """
    parsed: datetime | None

    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None

    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def criterion_matches(
    cashflow: Mapping[str, Any],
    criterion: Mapping[str, Any],
) -> bool:
    """Return whether one criterion matches a cashflow.

    Empty list_of_values means that the criterion imposes no restriction.
    exclude defaults to False, so criteria are inclusive unless explicitly
    marked as exclusions.
    """
    if not isinstance(criterion, Mapping):
        return False

    column_name = criterion.get("column_name")
    values = criterion.get("list_of_values")
    exclude = criterion.get("exclude", False)

    if not isinstance(column_name, str) or not column_name.strip():
        return False
    if not isinstance(values, list):
        return False
    if not isinstance(exclude, bool):
        return False

    if not values:
        return True

    if column_name not in cashflow:
        return False

    cashflow_value = cashflow[column_name]
    value_is_listed = cashflow_value in values

    return not value_is_listed if exclude else value_is_listed


def _effective_for_value_date(
    cashflow: Mapping[str, Any],
    netting_rule: Mapping[str, Any],
) -> bool:
    """Check inclusive rule effective dates against the cashflow value date."""
    value_date = _parse_date(cashflow.get("value_date"))
    if value_date is None:
        return False

    raw_start = netting_rule.get("start_date")
    raw_end = netting_rule.get("end_date")

    start_date = _parse_date(raw_start) if raw_start is not None else None
    end_date = _parse_date(raw_end) if raw_end is not None else None

    # A supplied but invalid date is a malformed rule, not an open bound.
    if raw_start is not None and start_date is None:
        return False
    if raw_end is not None and end_date is None:
        return False
    if start_date is not None and end_date is not None and start_date > end_date:
        return False

    if start_date is not None and value_date < start_date:
        return False
    if end_date is not None and value_date > end_date:
        return False

    return True


def netting_rule_matches(
    cashflow: Mapping[str, Any],
    netting_rule: Mapping[str, Any],
) -> bool:
    """Return True only when dates and every configured criterion match."""
    if not isinstance(cashflow, Mapping) or not isinstance(netting_rule, Mapping):
        return False

    criteria = netting_rule.get("criteria", [])
    if not isinstance(criteria, list):
        return False

    if not _effective_for_value_date(cashflow, netting_rule):
        return False

    return all(
        criterion_matches(cashflow, criterion)
        for criterion in criteria
    )


def select_netting_rule(
    cashflow: Mapping[str, Any],
    netting_rules: list[Mapping[str, Any]],
) -> dict[str, Any]:
    """Select the newest-created matching rule, otherwise default to GROSS.

    If multiple matching rules share the newest creation timestamp, selection
    is ambiguous. To avoid applying an arbitrary rule, the result is GROSS with
    AMBIGUOUS_RULE_PRECEDENCE. No business tie-break rule has been assumed.
    """
    if not isinstance(netting_rules, list):
        raise TypeError("netting_rules must be a list")

    candidates: list[tuple[datetime, Mapping[str, Any]]] = []

    for rule in netting_rules:
        if not isinstance(rule, Mapping):
            continue

        rule_id = rule.get("netting_rule_id")
        created_at = _parse_creation_timestamp(
            rule.get("creation_timestamp")
        )

        if not isinstance(rule_id, str) or not rule_id.strip() or created_at is None:
            continue
        if not netting_rule_matches(cashflow, rule):
            continue

        candidates.append((created_at, rule))

    if not candidates:
        return {
            "settlement_mode": GROSS,
            "selected_rule": None,
            "matching_rule_ids": [],
            "reason": "NO_MATCHING_NETTING_RULE",
        }

    candidates.sort(key=lambda candidate: candidate[0], reverse=True)
    newest_timestamp = candidates[0][0]
    newest_candidates = [
        rule
        for created_at, rule in candidates
        if created_at == newest_timestamp
    ]

    matching_rule_ids = [
        rule["netting_rule_id"]
        for _, rule in candidates
    ]

    if len(newest_candidates) != 1:
        return {
            "settlement_mode": GROSS,
            "selected_rule": None,
            "matching_rule_ids": matching_rule_ids,
            "reason": "AMBIGUOUS_RULE_PRECEDENCE",
            "ambiguous_rule_ids": [
                rule["netting_rule_id"] for rule in newest_candidates
            ],
        }

    selected_rule = newest_candidates[0]
    return {
        "settlement_mode": NET,
        "selected_rule": dict(selected_rule),
        "netting_rule_id": selected_rule["netting_rule_id"],
        "matching_rule_ids": matching_rule_ids,
        "reason": "MATCHED_NETTING_RULE",
    }
