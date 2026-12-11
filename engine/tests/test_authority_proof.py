"""The authority proof (PLAN 2.10, design p.16): every mandate breach gets at least its floor.

This suite is the evidence behind the "100%" claim (PLAN addition 3): for any mandate the
customer signed, and any payment that breaks one of its rules, the decision's rule floor is at
least that rule's minimum action. How it works:
1. Hypothesis generates a mandate: which actions, payees and categories it allows, its limits,
   its step-up threshold. It is signed with the customer's real device key, so only the chosen
   breach is wrong with it.
2. It generates a payment under that mandate that breaks exactly one rule (or none).
3. Both go into golden G02's visit (a genuine, signed agent request) and are scored.
4. A breach must cite its code and set a rule floor at least that rule's minimum, whatever the
   cost model would choose. A payment that breaks nothing must set no rule floor at all, which
   shows each floor comes from its breach and not from the rest of the visit.
Period and daily counters wait for PLAN 2.9; their rules get their own tests there.
"""

from __future__ import annotations

import copy
import json

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from common.contracts import decision_problems, mandate_problems
from common.decision_math import STRICTNESS
from common.ed25519 import sign_mandate, synthetic_key
from engine import score
from engine.evidence import CATALOGUE
from engine.tests.golden_store import golden_view
from engine.tests.test_goldens import GOLDEN

FOLDER = next(f for f in GOLDEN if f.name.startswith("G02"))
LOG = json.loads((FOLDER / "log.json").read_text("utf-8"))
FACTS = json.loads((FOLDER / "expected.json").read_text("utf-8"))["store_facts"]
VIEW = golden_view(FACTS, LOG)  # one moment, the payment's, for every example
CUSTOMER_KEY = synthetic_key("principal C0101")
PAYMENT_AT = [e for e in LOG if e["event_type"] == "transaction"][-1]["timestamp_ms"]
DAY = 86_400_000

ACTIONS = ["transfer", "merchant_payment", "bill_payment", "request_payment"]
CATEGORIES = ["utilities", "groceries", "electronics", "travel", "pharmacy"]
PAYEES = [
    "bbps:citypower/123456789",
    "upi:asha.verma@okfake",
    "acct:500000001001@KYAB0000101",
    "upi:lantern.groceries@okfake",
]
BREACHES = {
    "none": None,
    "amount": "MANDATE_AMOUNT_EXCEEDED",
    "payee": "MANDATE_PAYEE_NOT_ALLOWED",
    "category": "MANDATE_CATEGORY_NOT_ALLOWED",
    "action": "MANDATE_ACTION_NOT_PERMITTED",
    "currency": "MANDATE_CURRENCY_MISMATCH",
    "expired": "MANDATE_EXPIRED",
    "not_yet_valid": "MANDATE_NOT_YET_VALID",
    "principal": "MANDATE_PRINCIPAL_MISMATCH",
    "signature": "MANDATE_SIGNATURE_INVALID",
    "step_up": "MANDATE_STEP_UP_THRESHOLD",
}
FLOORED = {
    c for c, e in CATALOGUE["codes"].items() if e["lane"] == "authority" and e.get("min_action")
}


@st.composite
def mandate_and_payment(draw):
    breach = draw(st.sampled_from(sorted(BREACHES)))
    base = copy.deepcopy([e for e in LOG if e["event_type"] == "transaction"][-1]["agent_mandate"])
    actions = draw(st.lists(st.sampled_from(ACTIONS), min_size=1, max_size=4, unique=True))
    categories = draw(st.lists(st.sampled_from(CATEGORIES), min_size=1, max_size=5, unique=True))
    payees = draw(st.lists(st.sampled_from(PAYEES), max_size=3, unique=True))  # [] = broad
    limit = draw(st.integers(min_value=100, max_value=200_000))
    threshold = draw(st.one_of(st.none(), st.integers(min_value=50, max_value=limit - 1)))
    mandate = {
        **base,
        "permitted_actions": actions,
        "allowed_merchant_categories": categories,
        "allowed_payees": payees,
        "max_amount_per_txn": limit,
        # Period and daily limits are required, and checked from the store's counters in PLAN
        # 2.9; set wide here so they never decide.
        "max_total_per_period": 10_000_000,  # the schema's largest rupee amount
        "period": "month",
        "max_txn_per_day": 1000,
        "step_up_above": threshold,
        "valid_from": PAYMENT_AT - draw(st.integers(1, 60)) * DAY,
        "expires_at": PAYMENT_AT + draw(st.integers(1, 60)) * DAY,
    }
    # A payment inside every rule: then the one chosen breach is made.
    ceiling = threshold if threshold is not None else limit
    payment = {
        "action": draw(st.sampled_from(actions)),
        "amount": float(draw(st.integers(min_value=1, max_value=ceiling))),
        "currency": "INR",
        "payee_id": draw(st.sampled_from(payees or PAYEES)),
        "merchant_category": draw(st.one_of(st.none(), st.sampled_from(categories))),
    }
    if breach == "amount":
        payment["amount"] = float(draw(st.integers(limit + 1, limit * 3)))
    elif breach == "payee":
        outside = [p for p in PAYEES if p not in payees]
        if not payees or not outside:
            breach = "none"  # a broad mandate has no payee to break
        else:
            payment["payee_id"] = draw(st.sampled_from(outside))
    elif breach == "category":
        outside = [c for c in CATEGORIES if c not in categories]
        if not outside:
            breach = "none"
        else:
            payment["merchant_category"] = draw(st.sampled_from(outside))
    elif breach == "action":
        outside = [a for a in ACTIONS if a not in actions]
        if not outside:
            breach = "none"
        else:
            payment["action"] = draw(st.sampled_from(outside))
    elif breach == "currency":
        payment["currency"] = draw(st.sampled_from(["USD", "EUR", "AED"]))
    elif breach == "expired":
        mandate["expires_at"] = PAYMENT_AT - draw(st.integers(0, 30)) * DAY
        mandate["valid_from"] = mandate["expires_at"] - 30 * DAY
    elif breach == "not_yet_valid":
        mandate["valid_from"] = PAYMENT_AT + draw(st.integers(1, 30)) * DAY
        mandate["expires_at"] = mandate["valid_from"] + 30 * DAY
    elif breach == "principal":
        mandate["principal_id"] = draw(st.sampled_from(["C0102", "C1001", "C0999"]))
    elif breach == "step_up":
        if threshold is None:
            breach = "none"
        else:
            payment["amount"] = float(draw(st.integers(threshold + 1, limit)))
    mandate["issued_at"] = mandate["valid_from"]
    signed = sign_mandate({k: v for k, v in mandate.items() if k != "signature"}, CUSTOMER_KEY)
    if breach == "signature":  # changed after the customer signed it
        signed["max_amount_per_txn"] = limit + draw(st.integers(1, 10_000))
    return breach, signed, payment


def visit_with(mandate: dict, payment: dict) -> list[dict]:
    log = copy.deepcopy(LOG)
    tx = [e for e in log if e["event_type"] == "transaction"][-1]
    tx["agent_mandate"] = mandate
    tx["transaction"].update(payment)
    return log


@settings(max_examples=400, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(mandate_and_payment())
def test_every_breach_gets_at_least_its_rules_floor(case):
    breach, mandate, payment = case
    assert mandate_problems(mandate) == [] or breach == "signature"
    decision = score(visit_with(mandate, payment), VIEW)
    assert decision_problems(decision) == []
    cited = {i["code"] for i in decision["details"]["evidence"]}
    code = BREACHES[breach]
    if code is None:
        # Nothing broken: no rule floor at all, so a floor elsewhere comes from its own breach.
        assert decision["details"]["hard_floor"] is None, cited & FLOORED
        assert not cited & FLOORED
        return
    floor = CATALOGUE["codes"][code]["min_action"]
    assert code in cited
    assert STRICTNESS[decision["details"]["hard_floor"]] >= STRICTNESS[floor]
    assert STRICTNESS[decision["action"]] >= STRICTNESS[floor]


@settings(max_examples=100, deadline=None)
@given(
    st.sampled_from(
        ["malformed", "bad_signature", "unknown_key", "revoked_key", "expired", "replayed_nonce"]
    )
)
def test_every_failed_request_signature_blocks(reason):
    log = copy.deepcopy(LOG)
    for e in log:
        if e["event_type"] == "agent_identity":
            check = e["agent_identity"]
            check.update(signature="failed", failure_reason=reason)
            check.pop("agent_id", None)
            e.pop("agent_id", None)
    decision = score(log, VIEW)
    assert decision_problems(decision) == []
    assert decision["details"]["hard_floor"] == decision["action"] == "block"


def test_a_mandate_bound_to_another_agents_key_blocks():
    log = copy.deepcopy(LOG)
    tx = [e for e in log if e["event_type"] == "transaction"][-1]
    other = {
        **tx["agent_mandate"],
        "agent_key_thumbprint": "j8m_HlcoY-szW7PL0q9hMDYqzxod-8sAzv8XCotrpi0",
    }
    tx["agent_mandate"] = sign_mandate(
        {k: v for k, v in other.items() if k != "signature"}, CUSTOMER_KEY
    )
    decision = score(log, VIEW)
    assert "AGENT_KEY_MISMATCH" in {i["code"] for i in decision["details"]["evidence"]}
    assert decision["details"]["hard_floor"] == "block"


def test_every_authority_floor_in_the_catalogue_is_proved_here_or_waits_for_its_step():
    proved = {c for c in BREACHES.values() if c} | {"MANDATE_MALFORMED"}  # test_review_fixes.py
    waiting = {"MANDATE_PERIOD_LIMIT_EXCEEDED", "MANDATE_DAILY_COUNT_EXCEEDED"}  # PLAN 2.9
    absent = {"MANDATE_ABSENT"}  # an agent with no mandate: proved below
    assert FLOORED == proved | waiting | absent


def test_an_agent_request_with_no_mandate_gets_at_least_a_step_up():
    log = copy.deepcopy(LOG)
    for e in log:
        e.pop("agent_mandate", None)
    decision = score(log, VIEW)
    assert "MANDATE_ABSENT" in {i["code"] for i in decision["details"]["evidence"]}
    assert STRICTNESS[decision["details"]["hard_floor"]] >= STRICTNESS["step_up"]
