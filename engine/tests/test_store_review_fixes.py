"""The engine's part of the fixes from the independent review of the state store (2026-12-11).

Each starts from a golden session and changes the one thing the review found; each fails on the
code before the fix.
"""

from __future__ import annotations

from common.state_store import Write
from engine import score
from engine.lanes import customer_facts
from engine.score import exposure_of, session_of
from engine.tests.golden_store import golden_view
from engine.tests.test_review_fixes import codes, golden, payment


def test_a_reputation_record_the_lane_cannot_use_keeps_the_key_mismatch_block():
    # Review finding 4: one KeyError in the reputation read threw away AGENT_KEY_MISMATCH, so a
    # stolen mandate on a ₹500 payment came out as step-up with no rule floor.
    log, facts = golden("G07")
    payment(log)["transaction"]["amount"] = 500.0  # small: the cost alone would not block
    facts = {k: v for k, v in facts.items() if k != "A0666"}
    broken = [Write(0, "reputation", "A0666", "incidents", "set", 0, "test")]  # no "sessions"
    decision = score(log, golden_view(facts, log, broken))
    assert decision["details"]["hard_floor"] == "block"
    assert decision["action"] == "block"
    assert "AGENT_KEY_MISMATCH" in codes(decision)
    assert "authenticity" not in decision["details"]["degraded"]


def test_an_unknown_incident_count_is_not_a_good_reputation():
    # Review (plausible, fixed): a record with sessions but no incident count read as 0 incidents.
    log, facts = golden("G02")
    facts = {k: v for k, v in facts.items() if k != "A0007"}
    sessions_only = [Write(0, "reputation", "A0007", "sessions", "set", 22, "test")]
    decision = score(log, golden_view(facts, log, sessions_only))
    assert "AGENT_REPUTATION_GOOD" not in codes(decision)
    log, facts = golden("G02")  # with both counts known (22 sessions, 0 incidents) it is good
    assert "AGENT_REPUTATION_GOOD" in codes(score(log, golden_view(facts, log)))


def test_no_transfer_history_is_not_nothing_at_risk():
    # Review finding 6: an add-payee visit by a customer with a bill median but no transfers was
    # scored with ₹0 at stake.
    log, facts = golden("G01")  # C0101 has a median bill, no median transfer
    visit = [e for e in log if e["event_type"] not in ("transaction", "payment_outcome")]
    visit[-1] = {**visit[-1], "page": "/payees"}
    s = session_of(visit, golden_view(facts, visit))
    assert "transfer" not in s.customer["median_inr"]
    exposure, basis = exposure_of(s)
    assert basis == "login_capped" and exposure > 0


def test_a_memory_count_cannot_overwrite_what_the_profile_says():
    # Review (plausible, fixed): memory was spread last, so a future memory field named like a
    # profile fact (saved_payees, devices ...) would have replaced it.
    log, facts = golden("G01")
    shadow = [Write(0, "memory", "principal:C0101", "billers", "set", "nothing", "test")]
    view = golden_view(facts, log, shadow)
    registered = frozenset(facts["C0101"]["registered_billers"])
    assert customer_facts(view, "C0101")["billers"] == registered
