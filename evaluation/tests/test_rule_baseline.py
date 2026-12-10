"""Unit tests for the rule-based baseline (design p.27): one block per rule, then the edges.

Every hand-built log is first checked against the event contract, so the baseline is tested
on logs the bank could really write. The few deliberately broken values (a NaN amount, a
mandate that isn't an object) are built separately and say so.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from common.contracts import session_problems, to_base
from evaluation.baselines.rule_based import (
    NEW_PAYEE_STEP_UP_ABOVE_INR,
    RULE_ACTIONS,
    decide_rule_baseline,
)

ROOT = Path(__file__).resolve().parents[2]
# The contract's example: ₹5,000 per payment, bound to one citypower bill, utilities only.
EXAMPLE_MANDATE = json.loads(
    (ROOT / "contracts" / "examples" / "mandate.example.json").read_text(encoding="utf-8")
)
CITYPOWER = "bbps:citypower/123456789"
T0 = 1_793_626_500_000


# --- building small logs ---------------------------------------------------------------


def event(n: int, event_type: str, **fields) -> dict:
    return {
        "session_id": "S-baseline-test",
        "event_id": f"e{n:03d}",
        "timestamp_ms": T0 + 1000 * n,
        "event_type": event_type,
        **fields,
    }


def page(n: int, flag: bool | None = False) -> dict:
    return event(n, "page_view", page="/pay", client={"automation_flag": flag})


def payment(
    n: int,
    amount=1840.0,
    payee=CITYPOWER,
    new_payee=False,
    category="utilities",
    action="bill_payment",
    rail="bbps",
    mandate=None,
) -> dict:
    details = {
        "action": action,
        "amount": amount,
        "currency": "INR",
        "payee_id": payee,
        "new_payee": new_payee,
        "merchant_category": category,
        "rail": rail,
    }
    fields = {"transaction": details}
    if mandate is not None:
        fields["agent_mandate"] = mandate
    return event(n, "transaction", page="/pay", **fields)


def transfer(n: int, amount=1840.0, payee="upi:ramesh@okfake", new_payee=False, mandate=None):
    """A person-to-person transfer: no merchant category."""
    return payment(n, amount, payee, new_payee, None, "transfer", "upi", mandate)


def shop(n: int, category: str, mandate: dict) -> dict:
    """A ₹999 merchant payment in the given category."""
    return payment(n, 999.0, "merchant:m-0042", False, category, "merchant_payment", "upi", mandate)


def mandate(**changes) -> dict:
    """The example mandate with some fields changed; a value of None removes the field."""
    result = copy.deepcopy(EXAMPLE_MANDATE)
    for field, value in changes.items():
        if value is None:
            result.pop(field)
        else:
            result[field] = value
    return result


def decide(*events):
    log = list(events)
    assert session_problems(log) == [], "the test log itself must be a valid log"
    return decide_rule_baseline(log)


def rules(decision) -> list[str]:
    return [hit.rule for hit in decision.hits]


# --- allow -----------------------------------------------------------------------------


def test_a_human_paying_a_known_biller_is_allowed():
    decision = decide(page(1), payment(2))
    assert (decision.action, decision.hits, decision.decided_at) == ("allow", (), "e002")


def test_an_agent_payment_inside_its_mandate_is_allowed():
    assert decide(page(1), payment(2, mandate=mandate())).action == "allow"


# --- block: the mandate's amount, payee and category -----------------------------------


def test_the_amount_limit_is_inclusive():
    assert decide(payment(1, amount=5000, mandate=mandate())).action == "allow"
    decision = decide(payment(1, amount=5000.01, mandate=mandate()))
    assert (decision.action, rules(decision)) == ("block", ["mandate_amount"])


def test_a_payee_outside_the_bound_list_is_blocked():
    decision = decide(payment(1, payee="bbps:citypower/987654321", mandate=mandate()))
    assert (decision.action, rules(decision)) == ("block", ["mandate_payee"])


def test_bound_payees_match_in_any_spelling():
    # The issuer normalises, but a mandate is logged exactly as presented.
    loose = mandate(allowed_payees=["  BBPS:CityPower/123456789 "])
    assert decide(payment(1, mandate=loose)).action == "allow"


def test_an_empty_payee_list_is_a_broad_mandate():
    broad = mandate(allowed_payees=[])
    assert decide(payment(1, payee="bbps:citypower/987654321", mandate=broad)).action == "allow"


def test_a_category_outside_the_list_is_blocked():
    assert rules(decide(shop(1, "electronics", mandate(allowed_payees=[])))) == ["mandate_category"]


def test_an_empty_category_list_allows_no_merchant_payment():
    no_shops = mandate(allowed_payees=[], allowed_merchant_categories=[])
    assert rules(decide(shop(1, "utilities", no_shops))) == ["mandate_category"]


def test_a_payment_without_a_category_skips_the_category_check():
    no_shops = mandate(allowed_payees=[], allowed_merchant_categories=[])
    assert decide(transfer(1, mandate=no_shops)).action == "allow"


# --- a mandate the baseline can't check counts as broken -------------------------------


def test_an_unreadable_mandate_is_blocked():
    decision = decide(payment(1, mandate={"unreadable_mandate": "not_json"}))
    assert (decision.action, rules(decision)) == (
        "block",
        ["mandate_amount", "mandate_payee", "mandate_category"],
    )


@pytest.mark.parametrize(
    ("field", "rule"),
    [
        ("max_amount_per_txn", "mandate_amount"),
        ("allowed_payees", "mandate_payee"),
        ("allowed_merchant_categories", "mandate_category"),
    ],
)
@pytest.mark.parametrize("broken", [None, "5000", True, {"any": 1}])
def test_a_missing_or_wrong_typed_field_breaks_only_its_own_check(field, rule, broken):
    decision = decide(payment(1, mandate=mandate(**{field: broken})))
    assert (decision.action, rules(decision)) == ("block", [rule])


def test_a_mandate_that_is_not_an_object_is_blocked():
    # Not a valid log (the contract wants an object), so built without the contract check.
    log = [payment(1, mandate=["not", "a", "mandate"])]
    assert decide_rule_baseline(log).action == "block"


def test_without_a_mandate_no_mandate_rule_can_fire():
    # An agent with no mandate is KYA's MANDATE_ABSENT step-up, not the baseline's.
    assert decide(transfer(1, amount=9500.0, payee="upi:x@okfake")).action == "allow"


# --- step-up: the automation flag and new payees ---------------------------------------


def test_an_automation_flag_steps_up_and_counts_once():
    decision = decide(page(1, flag=True), page(2, flag=True), payment(3))
    assert (decision.action, decision.hits[0].event_id, rules(decision)) == (
        "step_up",
        "e001",
        ["automation_flag"],
    )


@pytest.mark.parametrize("flag", [False, None])
def test_a_flag_that_is_false_or_not_reported_is_no_flag(flag):
    assert decide(page(1, flag=flag), payment(2)).action == "allow"


def test_a_new_payee_steps_up_only_strictly_above_the_threshold():
    at = transfer(1, amount=float(NEW_PAYEE_STEP_UP_ABOVE_INR), new_payee=True)
    assert decide(at).action == "allow"
    above = transfer(1, amount=NEW_PAYEE_STEP_UP_ABOVE_INR + 0.01, new_payee=True)
    assert rules(decide(above)) == ["new_payee_amount"]


def test_a_large_payment_to_a_known_payee_is_not_stepped_up():
    assert decide(transfer(1, amount=48000.0)).action == "allow"


def test_an_amount_that_is_not_a_finite_number_counts_as_over_every_limit():
    # The bank once let a NaN transfer through (CONTEXT §6, bug 1); NaN > x is always False.
    for amount in (float("nan"), float("inf")):
        assert decide_rule_baseline([payment(1, amount=amount, new_payee=True)]).action == "step_up"
        with_mandate = payment(1, amount=amount, mandate=mandate())
        assert rules(decide_rule_baseline([with_mandate])) == ["mandate_amount"]


# --- which events the decision sees ----------------------------------------------------


def test_nothing_after_the_last_payment_is_read():
    outcome = event(
        3,
        "payment_outcome",
        payment_outcome={
            "transaction_event_id": "e002",
            "decided_action": "allow",
            "status": "executed",
        },
    )
    decision = decide(page(1), payment(2), outcome, page(4, flag=True))
    assert (decision.action, decision.decided_at) == ("allow", "e002")


def test_a_session_without_payments_is_decided_at_its_last_event():
    decision = decide(page(1), page(2, flag=True))
    assert (decision.action, decision.decided_at) == ("step_up", "e002")


def test_every_payment_is_checked_and_the_strictest_rule_wins():
    decision = decide(
        page(1, flag=True),
        payment(2, amount=9500.0, mandate=mandate()),  # over the ₹5,000 limit
        payment(3, mandate=mandate()),  # fine on its own
    )
    assert decision.action == "block"
    assert [(hit.rule, hit.event_id, hit.action) for hit in decision.hits] == [
        ("automation_flag", "e001", "step_up"),
        ("mandate_amount", "e002", "block"),
    ]


def test_the_baseline_never_holds():
    assert set(RULE_ACTIONS.values()) == {"block", "step_up"}


def test_an_empty_log_is_refused():
    with pytest.raises(ValueError):
        decide_rule_baseline([])


# --- found by the independent review (step 1.11) ---------------------------------------


def test_huge_whole_numbers_are_compared_without_crashing():
    # JSON integers have no size limit, and the mandate header carries 400 digits easily.
    huge = 10**400
    assert decide(payment(1, mandate=mandate(max_amount_per_txn=huge))).action == "allow"
    assert rules(decide(payment(1, amount=huge, mandate=mandate()))) == ["mandate_amount"]
    assert rules(decide(transfer(1, amount=huge, new_payee=True))) == ["new_payee_amount"]


def test_the_mandate_is_read_literally():
    # A junk entry matches nothing, but doesn't hide the payee that is bound; a limit outside
    # the mandate format still means what it says. Format is the authority lane's job.
    with_junk = mandate(allowed_payees=[CITYPOWER, 7], allowed_merchant_categories=["utilities", 5])
    assert decide(payment(1, mandate=with_junk)).action == "allow"
    assert rules(decide(payment(1, mandate=mandate(allowed_payees=[7])))) == ["mandate_payee"]
    assert decide(payment(1, amount=5000.25, mandate=mandate(max_amount_per_txn=5000.5))).hits == ()


def test_a_payment_outcome_is_never_read_even_before_the_decision_point():
    outcome = event(
        3,
        "payment_outcome",
        client={"automation_flag": True},  # the bank never writes one; still not read
        payment_outcome={
            "transaction_event_id": "e002",
            "decided_action": "allow",
            "status": "executed",
        },
    )
    assert decide(page(1), payment(2), outcome, payment(4)).action == "allow"


def test_a_flag_riding_on_an_extended_event_is_lost_in_a_base_log():
    # telemetry.js attaches the browser's details to the first event of each page, often an
    # input_change or mouse_move. to_base() drops those, so a base-only log can lose the
    # flag, for KYA's actor lane too (carried to the schema-stress study, PLAN 4.7).
    typed = event(
        2,
        "input_change",
        page="/pay",
        element_id="amount",
        client={"automation_flag": True},
        input_change={"source": "programmatic", "length": 4, "value": "1840"},
    )
    log = [event(1, "page_view", page="/pay"), typed, payment(3)]
    assert session_problems(log) == []
    assert decide_rule_baseline(log).action == "step_up"
    assert decide_rule_baseline(to_base(log)).action == "allow"
