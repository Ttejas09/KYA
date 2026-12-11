"""One test per problem the independent review of the scoring core found (2026-12-11).

Each starts from a golden session and changes the one thing the review changed.
"""

from __future__ import annotations

import copy
import json

import pytest

from common.contracts import decision_problems
from engine import score as score_with_view
from engine.lanes import LANES
from engine.tests.golden_store import golden_view
from engine.tests.test_goldens import GOLDEN


def golden(prefix: str) -> tuple[list[dict], dict]:
    folder = next(f for f in GOLDEN if f.name.startswith(prefix))
    expected = json.loads((folder / "expected.json").read_text("utf-8"))
    log = json.loads((folder / "log.json").read_text("utf-8"))
    return log, expected["store_facts"]


def score(log: list[dict], facts: dict) -> dict:
    """Score with a fresh store holding the golden's facts, viewed at the log's own moment."""
    return score_with_view(log, golden_view(facts, log))


def payment(log: list[dict]) -> dict:
    return [e for e in log if e["event_type"] == "transaction"][-1]


def codes(decision: dict) -> set[str]:
    return {i["code"] for i in decision["details"]["evidence"]}


@pytest.mark.parametrize(
    "mandate",
    [
        {"unreadable_mandate": 1},  # not a string: the reason's words once crashed the lane
        "forged far-future dates",
    ],
)
def test_a_crafted_mandate_cannot_crash_its_way_down_from_block(mandate):
    log, state = golden("G04")
    pay = payment(log)
    pay["transaction"]["amount"] = 200.0  # small enough that cost alone would not block
    if mandate == "forged far-future dates":
        pay["agent_mandate"].update(issued_at=0, valid_from=9e15, expires_at=9e15 + 1)
    else:
        pay["agent_mandate"] = mandate
    decision = score(log, state)
    assert decision_problems(decision) == []
    assert decision["action"] == decision["details"]["hard_floor"] == "block"
    assert "authority" not in decision["details"]["degraded"]


def test_if_the_mandate_checks_fail_anyway_the_payment_is_still_blocked(monkeypatch):
    def broken(_session, _state):
        raise RuntimeError("a bug in a check")

    monkeypatch.setitem(LANES, "authority", broken)
    log, state = golden("G02")  # a genuine mandate: the block comes from the failure alone
    payment(log)["transaction"]["amount"] = 10.0
    decision = score(log, state)
    assert decision_problems(decision) == []
    assert "authority" in decision["details"]["degraded"]
    assert decision["action"] == "block" and "MANDATE_MALFORMED" in codes(decision)


def test_a_forged_mandate_lends_no_support_to_its_payee():
    log, state = golden("G04")
    pay = payment(log)
    pay["agent_mandate"]["allowed_payees"] = [
        pay["transaction"]["payee_id"]
    ]  # breaks the signature
    decision = score(log, state)
    assert "MANDATE_SIGNATURE_INVALID" in codes(decision)
    assert "PAYEE_FROM_MANDATE" not in codes(decision)


def test_within_every_limit_is_claimed_only_once_every_limit_was_checked_and_none_fired():
    # Before PLAN 2.9 the period and daily counters went unchecked, so the claim was never made;
    # now the authority lane checks them against the store (item 6), and G02 is within all.
    log, state = golden("G02")  # its mandate has period and daily limits
    assert "MANDATE_WITHIN_SCOPE" in codes(score(log, state))
    expired = copy.deepcopy(log)
    m = payment(expired)["agent_mandate"]
    for e in expired:
        e["timestamp_ms"] += m["expires_at"] - m["valid_from"]
    assert "MANDATE_WITHIN_SCOPE" not in codes(score(expired, state))


def test_the_counterfactual_never_promises_what_another_rule_would_still_block():
    log, state = golden("G04")  # amount and payee breaches, but also a transfer not permitted
    decision = score(log, state)
    assert "MANDATE_ACTION_NOT_PERMITTED" in codes(decision)
    assert decision["details"]["counterfactual"] is None


def test_a_payee_filled_in_by_an_outside_link_is_seen_in_the_bank_s_own_spelling():
    log, state = golden("G05")
    landing = next(e for e in log if e["event_id"] == "e019")  # arrives from the outside site
    landing["page_view"]["prefill"] = [{"element_id": "account_number", "value": "50100012345678"}]
    assert "PAYEE_FROM_OUTSIDE_LINK" in codes(score(log, state))
