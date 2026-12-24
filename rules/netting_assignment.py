"""Orchestrate assignment of incoming cashflows to NET or GROSS processing.

This module connects deterministic rule selection with netting-key and
linkage-ID generation. It also creates cancellation reversal rows from the
previously persisted netting assignment without re-evaluating current rules.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping

from rules.netting_key import generate_netting_identity
from rules.netting_rules import GROSS, select_netting_rule


def assign_cashflow_to_netting(
    cashflow: Mapping[str, Any],
    netting_rules: list[Mapping[str, Any]],
    delimiter: str = "|",
) -> dict[str, Any]:
    """Assign an arriving cashflow to NET or default GROSS processing.

    A matching rule is selected using value date and configured criteria.
    For NET, the generated key and rule ID are persisted onto a copy of the
    incoming cashflow record. For GROSS, no netting ledger row is created.
    """
    if not isinstance(cashflow, Mapping):
        raise TypeError("cashflow must be a mapping")

    selection = select_netting_rule(cashflow, netting_rules)

    if selection["settlement_mode"] == GROSS:
        return {
            **selection,
            "netting_assignment": None,
            "netting_cashflow_record": None,
        }

    selected_rule = selection["selected_rule"]
    identity = generate_netting_identity(
        cashflow=cashflow,
        netting_rule=selected_rule,
        delimiter=delimiter,
    )

    # Never mutate the source business cashflow object.
    netting_record = deepcopy(dict(cashflow))
    netting_record.update(identity)

    return {
        **selection,
        "netting_assignment": identity,
        "netting_cashflow_record": netting_record,
    }


def create_cancellation_reversal(
    original_netting_record: Mapping[str, Any],
) -> dict[str, Any]:
    """Create a reversal by copying the original row and changing status only.

    The original netting_key, netting_rule_id, linkage_id, amount, direction,
    event, and all other fields remain unchanged. This function deliberately
    has no netting-rule argument and cannot re-evaluate current metadata.
    """
    if not isinstance(original_netting_record, Mapping):
        raise TypeError("original_netting_record must be a mapping")

    original_status = original_netting_record.get("cashflow_status")
    if not isinstance(original_status, str) or original_status.strip().upper() != "NEW":
        raise ValueError(
            "Only a NEW netting cashflow record can be reversed"
        )

    required_identity_fields = (
        "netting_key",
        "netting_rule_id",
        "linkage_id",
    )
    missing = [
        field
        for field in required_identity_fields
        if not original_netting_record.get(field)
    ]
    if missing:
        raise ValueError(
            "Original netting record is missing persisted identity fields: "
            + ", ".join(missing)
        )

    reversal = deepcopy(dict(original_netting_record))
    reversal["cashflow_status"] = "CANCELLED"
    return reversal
