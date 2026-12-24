"""Minimal NEW, AMEND and DELETE processing for the training netting ledger."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping, Sequence

from data.netting_database import NettingDatabase
from rules.netting_assignment import (
    assign_cashflow_to_netting,
    create_cancellation_reversal,
)


def process_cashflow_event(
    database: NettingDatabase,
    cashflow: Mapping[str, Any],
    event: str,
    netting_rules: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Append the ledger effect of one cashflow lifecycle event.

    NEW: assign the cashflow and append it only when it is NET.
    AMEND: reverse the stored prior version, then re-evaluate and append the
           amended version if it matches a current netting rule.
    DELETE: reverse the stored prior version and append a zero-contribution
            DELETE row using the prior persisted netting assignment.
    """
    if not isinstance(cashflow, Mapping):
        raise TypeError("cashflow must be a mapping")
    if not isinstance(netting_rules, Sequence) or isinstance(netting_rules, (str, bytes)):
        raise TypeError("netting_rules must be a sequence")
    if not isinstance(event, str):
        raise ValueError("event must be NEW, AMEND or DELETE")

    normalized_event = event.strip().upper()
    if normalized_event not in {"NEW", "AMEND", "DELETE"}:
        raise ValueError("event must be NEW, AMEND or DELETE")

    incoming = deepcopy(dict(cashflow))
    incoming["cashflow_event"] = normalized_event
    incoming["cashflow_status"] = "NEW"

    client_id = incoming.get("client_id")
    cashflow_id = incoming.get("cashflow_id")
    if not isinstance(client_id, str) or not client_id.strip():
        raise ValueError("cashflow must contain a non-empty client_id")
    if not isinstance(cashflow_id, str) or not cashflow_id.strip():
        raise ValueError("cashflow must contain a non-empty cashflow_id")

    previous = database.get_active_cashflow_record(client_id, cashflow_id)

    if normalized_event == "NEW":
        if previous is not None:
            raise ValueError(
                f"Active cashflow already exists: {client_id}/{cashflow_id}"
            )

        assignment = assign_cashflow_to_netting(incoming, list(netting_rules))
        new_record = assignment["netting_cashflow_record"]
        inserted = [new_record] if new_record is not None else []
        if inserted:
            database.insert_cashflow_records(inserted)

        return {
            "event": normalized_event,
            "settlement_mode": assignment["settlement_mode"],
            "inserted_record_count": len(inserted),
            "netting_cashflow_records": inserted,
            "netting_assignment": assignment["netting_assignment"],
        }

    if previous is None:
        raise ValueError(
            f"No active cashflow found for {client_id}/{cashflow_id}"
        )

    reversal = create_cancellation_reversal(previous)

    if normalized_event == "DELETE":
        # DELETE has no financial contribution. Keep the previous assignment
        # for audit; only an AMEND's new version is matched against new rules.
        delete_record = deepcopy(previous)
        delete_record["cashflow_event"] = "DELETE"
        delete_record["cashflow_status"] = "NEW"
        inserted = [reversal, delete_record]
        database.insert_cashflow_records(inserted)
        return {
            "event": normalized_event,
            "settlement_mode": "NET",
            "inserted_record_count": len(inserted),
            "netting_cashflow_records": inserted,
            "netting_assignment": {
                "netting_key": previous["netting_key"],
                "netting_rule_id": previous["netting_rule_id"],
                "linkage_id": previous["linkage_id"],
            },
        }

    assignment = assign_cashflow_to_netting(incoming, list(netting_rules))
    new_record = assignment["netting_cashflow_record"]
    inserted = [reversal]
    if new_record is not None:
        inserted.append(new_record)

    # Both rows are validated before insertion; a single batch keeps the
    # version reversal and replacement together in this in-memory exercise.
    database.insert_cashflow_records(inserted)

    return {
        "event": normalized_event,
        "settlement_mode": assignment["settlement_mode"],
        "inserted_record_count": len(inserted),
        "netting_cashflow_records": inserted,
        "netting_assignment": assignment["netting_assignment"],
        "previous_netting_assignment": {
            "netting_key": previous["netting_key"],
            "netting_rule_id": previous["netting_rule_id"],
            "linkage_id": previous["linkage_id"],
        },
    }
