from decimal import Decimal

from rules.netting_assignment import assign_cashflow_to_netting
from rules.netting_calculator import calculate_net_cashflow
from rules.netting_rules import GROSS, NET


VALUE_DATE = "2026-01-15"


def make_cashflow(
    cashflow_id,
    client_id,
    account_id,
    direction,
    amount,
    currency="USD",
):
    return {
        "cashflow_id": cashflow_id,
        "client_id": client_id,
        "trading_account_id": account_id,
        "currency": currency,
        "product": "FX_SPOT",
        "value_date": VALUE_DATE,
        "amount": amount,
        "direction": direction,
        "cashflow_event": "NEW",
        "cashflow_status": "NEW",
    }


def make_rule(
    rule_id,
    master_account,
    created,
    account_ids,
    client_id="IBM",
):
    return {
        "netting_rule_id": rule_id,
        "start_date": "2026-01-01",
        "end_date": "2026-12-31",
        "criteria": [
            {
                "column_name": "client_id",
                "list_of_values": [client_id],
                "exclude": False,
            },
            {
                "column_name": "trading_account_id",
                "list_of_values": account_ids,
                "exclude": False,
            },
        ],
        "master_account": master_account,
        "group_by_fields": ["currency", "value_date"],
        "creation_timestamp": created,
    }


def test_multi_account_netting_and_gross_assignment_end_to_end():
    # ACC_A is eligible for both its older dedicated rule and the newer
    # shared-pool rule. The newest matching rule must win.
    rules = [
        make_rule(
            "NR_A_OLD",
            "IBM_A_OLD_MASTER",
            "2026-01-01T08:00:00Z",
            ["ACC_A"],
        ),
        make_rule(
            "NR_SHARED_AB",
            "IBM_SHARED_MASTER",
            "2026-01-01T09:00:00Z",
            ["ACC_A", "ACC_B"],
        ),
        make_rule(
            "NR_C",
            "IBM_C_MASTER",
            "2026-01-01T08:30:00Z",
            ["ACC_C"],
        ),
    ]

    incoming_cashflows = [
        make_cashflow("CF_A", "IBM", "ACC_A", "PAY", "100.00"),
        make_cashflow("CF_B", "IBM", "ACC_B", "RECEIVE", "70.00"),
        make_cashflow("CF_C", "IBM", "ACC_C", "PAY", "40.00"),
        make_cashflow("CF_D", "IBM", "ACC_D", "PAY", "500.00"),
        # Same trading-account ID as ACC_A, but a different client boundary.
        make_cashflow("CF_OTHER_CLIENT", "ACME", "ACC_A", "PAY", "900.00"),
    ]

    results = [
        assign_cashflow_to_netting(cashflow, rules)
        for cashflow in incoming_cashflows
    ]
    result_by_id = {
        cashflow["cashflow_id"]: result
        for cashflow, result in zip(incoming_cashflows, results)
    }

    # ACC_A and ACC_B join one shared pool under the latest matching rule.
    assigned_a = result_by_id["CF_A"]
    assigned_b = result_by_id["CF_B"]
    assert assigned_a["settlement_mode"] == NET
    assert assigned_b["settlement_mode"] == NET
    assert assigned_a["netting_rule_id"] == "NR_SHARED_AB"
    assert assigned_b["netting_rule_id"] == "NR_SHARED_AB"
    assert assigned_a["netting_assignment"] == assigned_b["netting_assignment"]

    # ACC_C nets independently, despite sharing client, currency and date.
    assigned_c = result_by_id["CF_C"]
    assert assigned_c["settlement_mode"] == NET
    assert assigned_c["netting_rule_id"] == "NR_C"
    assert (
        assigned_c["netting_assignment"]["linkage_id"]
        != assigned_a["netting_assignment"]["linkage_id"]
    )

    # No matching rule means GROSS and no row enters the netting ledger.
    for cashflow_id in ("CF_D", "CF_OTHER_CLIENT"):
        gross_result = result_by_id[cashflow_id]
        assert gross_result["settlement_mode"] == GROSS
        assert gross_result["netting_cashflow_record"] is None

    # Only NET-assigned records are passed into the incremental ledger
    # calculation. GROSS records cannot accidentally enter either pool.
    netting_ledger = [
        result["netting_cashflow_record"]
        for result in results
        if result["settlement_mode"] == NET
    ]

    shared_identity = assigned_a["netting_assignment"]
    shared_net = calculate_net_cashflow(
        netting_ledger,
        shared_identity["netting_key"],
        shared_identity["netting_rule_id"],
    )
    assert shared_net["pay_total"] == Decimal("100.00")
    assert shared_net["receive_total"] == Decimal("70.00")
    assert shared_net["amount"] == Decimal("30.00")
    assert shared_net["direction"] == "PAY"
    assert shared_net["cashflow_record_count"] == 2

    independent_identity = assigned_c["netting_assignment"]
    independent_net = calculate_net_cashflow(
        netting_ledger,
        independent_identity["netting_key"],
        independent_identity["netting_rule_id"],
    )
    assert independent_net["pay_total"] == Decimal("40.00")
    assert independent_net["receive_total"] == Decimal("0")
    assert independent_net["amount"] == Decimal("40.00")
    assert independent_net["direction"] == "PAY"
    assert independent_net["cashflow_record_count"] == 1



def test_client_id_isolation_is_mandatory_even_for_unrestricted_rule():
    # This deliberately broad rule has no client_id criterion. Both clients
    # match the same rule, master account, currency, value date and group.
    unrestricted_rule = {
        "netting_rule_id": "NR_GLOBAL",
        "start_date": "2026-01-01",
        "end_date": "2026-12-31",
        "criteria": [],
        "master_account": "GLOBAL_MASTER",
        "group_by_fields": ["currency", "value_date"],
        "creation_timestamp": "2026-01-01T09:00:00Z",
    }
    rules = [unrestricted_rule]

    ibm_cashflow = make_cashflow(
        "CF_IBM", "IBM", "ACC_SHARED", "PAY", "100.00"
    )
    acme_cashflow = make_cashflow(
        "CF_ACME", "ACME", "ACC_SHARED", "RECEIVE", "90.00"
    )

    ibm_assignment = assign_cashflow_to_netting(ibm_cashflow, rules)
    acme_assignment = assign_cashflow_to_netting(acme_cashflow, rules)

    assert ibm_assignment["settlement_mode"] == NET
    assert acme_assignment["settlement_mode"] == NET
    assert ibm_assignment["netting_rule_id"] == acme_assignment["netting_rule_id"]
    assert (
        ibm_assignment["netting_assignment"]["netting_key"]
        != acme_assignment["netting_assignment"]["netting_key"]
    )
    assert ibm_assignment["netting_assignment"]["netting_key"].startswith("IBM|")
    assert acme_assignment["netting_assignment"]["netting_key"].startswith("ACME|")

    ledger = [
        ibm_assignment["netting_cashflow_record"],
        acme_assignment["netting_cashflow_record"],
    ]

    ibm_identity = ibm_assignment["netting_assignment"]
    ibm_net = calculate_net_cashflow(
        ledger,
        ibm_identity["netting_key"],
        ibm_identity["netting_rule_id"],
    )
    assert ibm_net["pay_total"] == Decimal("100.00")
    assert ibm_net["receive_total"] == Decimal("0")
    assert ibm_net["amount"] == Decimal("100.00")
    assert ibm_net["direction"] == "PAY"

    acme_identity = acme_assignment["netting_assignment"]
    acme_net = calculate_net_cashflow(
        ledger,
        acme_identity["netting_key"],
        acme_identity["netting_rule_id"],
    )
    assert acme_net["pay_total"] == Decimal("0")
    assert acme_net["receive_total"] == Decimal("90.00")
    assert acme_net["amount"] == Decimal("90.00")
    assert acme_net["direction"] == "RECEIVE"
