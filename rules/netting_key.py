"""Generate deterministic netting keys and linkage IDs.

Client ID is a mandatory first-level isolation boundary. The master account
is also always part of the key. Additional key components are resolved from
configured group_by_fields in their configured order. The netting rule ID is
kept out of the netting key and combined with it only in the linkage ID.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Mapping


def _serialize_component(value: Any, field_name: str) -> str:
    """Serialize supported scalar key values in a stable representation."""
    if value is None:
        raise ValueError(f"Netting key field {field_name!r} cannot be None")

    if isinstance(value, datetime):
        serialized = value.isoformat()
    elif isinstance(value, date):
        serialized = value.isoformat()
    elif isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError(
                f"Netting key field {field_name!r} must be a finite Decimal"
            )
        serialized = format(value, "f")
    elif isinstance(value, (str, int, bool)):
        serialized = str(value)
    else:
        raise TypeError(
            f"Unsupported value type for netting key field {field_name!r}: "
            f"{type(value).__name__}"
        )

    if serialized == "":
        raise ValueError(f"Netting key field {field_name!r} cannot be empty")

    return serialized


def _escape_component(value: str, delimiter: str) -> str:
    """Escape backslashes and delimiters so values cannot collide."""
    return value.replace("\\", "\\\\").replace(delimiter, "\\" + delimiter)


def _join_components(components: list[str], delimiter: str) -> str:
    if not isinstance(delimiter, str) or not delimiter:
        raise ValueError("delimiter must be a non-empty string")

    return delimiter.join(
        _escape_component(component, delimiter)
        for component in components
    )


def generate_netting_key(
    cashflow: Mapping[str, Any],
    netting_rule: Mapping[str, Any],
    delimiter: str = "|",
) -> str:
    """Generate a key that cannot combine cashflows from different clients.

    client_id is mandatory and always leads the key, followed by master_account.
    group_by_fields then contribute in their configured order. If either
    mandatory field is also listed in group_by_fields, it is included once.
    Field names are resolved exactly as supplied; no implicit aliases are
    guessed (for example, CCY must be mapped to the actual cashflow key first).
    """
    if not isinstance(cashflow, Mapping):
        raise TypeError("cashflow must be a mapping")
    if not isinstance(netting_rule, Mapping):
        raise TypeError("netting_rule must be a mapping")

    client_id = cashflow.get("client_id")
    if not isinstance(client_id, str) or not client_id.strip():
        raise ValueError("cashflow must contain a non-empty client_id")

    master_account = netting_rule.get("master_account")
    group_by_fields = netting_rule.get("group_by_fields")

    if not isinstance(master_account, str) or not master_account.strip():
        raise ValueError("netting rule must contain a non-empty master_account")
    if not isinstance(group_by_fields, list) or not group_by_fields:
        raise ValueError("netting rule must contain non-empty group_by_fields")

    if any(
        not isinstance(field, str) or not field.strip()
        for field in group_by_fields
    ):
        raise ValueError("group_by_fields must contain non-empty field names")

    if len(set(group_by_fields)) != len(group_by_fields):
        raise ValueError("group_by_fields must not contain duplicate fields")

    # These two dimensions are mandatory regardless of configurable grouping.
    ordered_fields = ["client_id", "master_account"] + [
        field
        for field in group_by_fields
        if field not in {"client_id", "master_account"}
    ]

    components: list[str] = []
    for field_name in ordered_fields:
        if field_name == "client_id":
            value = client_id
        elif field_name == "master_account":
            value = master_account
        else:
            value = cashflow.get(field_name)
        components.append(_serialize_component(value, field_name))

    return _join_components(components, delimiter)


def generate_linkage_id(
    netting_key: str,
    netting_rule_id: str,
    delimiter: str = "|",
) -> str:
    """Combine the netting key and rule ID into the net's linkage identity."""
    if not isinstance(netting_key, str) or not netting_key:
        raise ValueError("netting_key must be a non-empty string")
    if not isinstance(netting_rule_id, str) or not netting_rule_id.strip():
        raise ValueError("netting_rule_id must be a non-empty string")

    return _join_components([netting_key, netting_rule_id], delimiter)


def generate_netting_identity(
    cashflow: Mapping[str, Any],
    netting_rule: Mapping[str, Any],
    delimiter: str = "|",
) -> dict[str, str]:
    """Generate both identifiers from one selected netting rule."""
    netting_rule_id = netting_rule.get("netting_rule_id")
    if not isinstance(netting_rule_id, str) or not netting_rule_id.strip():
        raise ValueError("netting rule must contain a non-empty netting_rule_id")

    netting_key = generate_netting_key(
        cashflow=cashflow,
        netting_rule=netting_rule,
        delimiter=delimiter,
    )
    linkage_id = generate_linkage_id(
        netting_key=netting_key,
        netting_rule_id=netting_rule_id,
        delimiter=delimiter,
    )

    return {
        "netting_key": netting_key,
        "netting_rule_id": netting_rule_id,
        "linkage_id": linkage_id,
    }
