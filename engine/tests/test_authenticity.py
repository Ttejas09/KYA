"""The authenticity lane's checks (PLAN 2.11, design p.14): every row of the table gets its floor.

How it works: golden G02 is a genuine agent (A0007) paying inside the mandate its customer
signed. Its visit has two signature checks: the login request's and the payment request's. The
proof rewrites them with every verdict the gateway can give (or removes them), keeps, removes,
rebinds or forges the mandate, and fixes the actor lane's answer to each class (or breaks it).
That space is finite, so every combination is scored, not a sample. For each one the decision's
rule floor must be exactly what the table says:

    a failed check anywhere in the visit          block (rows 1 and 4; PLAN 2.11's race rule)
    a forged mandate                              block (row 3, the authority lane's check)
    a mandate bound to another agent's key        block (row 2: a stolen mandate)
    a genuine mandate and an unsigned request     block (row 2: no key signed, so not that key;
      anywhere in the visit                       the race rule again)
    no mandate, and an agent is driving           step-up (row 5; an agent request, or the actor
                                                  lane reads a bot or an AI agent)
    otherwise                                     none (G02's payment breaks nothing)

The class alone never sets more than a step-up (fairness, p.14). The registry re-check at the
decision moment (PLAN 2.11, from 1.8) has its own tests below.
"""

from __future__ import annotations

import copy
import itertools
import json
from unittest import mock

from common import state_items as si
from common.contracts import decision_problems
from common.decision_math import STRICTNESS
from common.ed25519 import sign_mandate, synthetic_key
from common.state_store import Write
from engine import score
from engine.actor_model import CLASS_CODES, ActorEstimate
from engine.evidence import CATALOGUE, item
from engine.score import score_with_timings
from engine.tests.golden_store import REGISTRY_FILE, golden_view
from engine.tests.test_goldens import GOLDEN

FOLDER = next(f for f in GOLDEN if f.name.startswith("G02"))
LOG = json.loads((FOLDER / "log.json").read_text("utf-8"))
FACTS = json.loads((FOLDER / "expected.json").read_text("utf-8"))["store_facts"]
VIEW = golden_view(FACTS, LOG)
CUSTOMER_KEY = synthetic_key("principal C0101")
A0007_KID = "kPrK_qmxVWaYVA9wwBF6Iuo3vVzz7TxHCTwXBygrS4k"
OTHER_KID = "j8m_HlcoY-szW7PL0q9hMDYqzxod-8sAzv8XCotrpi0"  # a well-formed key nobody registered
FAILURES = ["malformed", "bad_signature", "unknown_key", "revoked_key", "expired", "replayed_nonce"]
VERDICTS = ["verified", "absent", *(f"failed:{r}" for r in FAILURES)]
MANDATES = ["genuine", "none", "other_key", "forged"]
CLASSES = ["human", "scripted_bot", "llm_agent", "degraded"]
AUTOMATED = {"scripted_bot", "llm_agent"}
FLOORED = {
    c for c, e in CATALOGUE["codes"].items() if e["lane"] == "authenticity" and e.get("min_action")
}


def actor_answer(agent_class: str):
    """A stand-in for model A that names `agent_class` (or fails, as a broken model would)."""

    def estimate(events):
        if agent_class == "degraded":
            raise RuntimeError("model A unavailable")
        probabilities = {c: 0.9 if c == agent_class else 0.05 for c in CLASS_CODES}
        found = [item(CLASS_CODES[agent_class], [events[-1]["event_id"]], signal="a test")]
        return ActorEstimate(probabilities, agent_class, found)

    return estimate


def signed(mandate: dict) -> dict:
    return sign_mandate({k: v for k, v in mandate.items() if k != "signature"}, CUSTOMER_KEY)


def visit(verdicts: tuple[str, ...] | None, mandate: str) -> list[dict]:
    """G02 with its two checks given these verdicts (None: no check logged at all), and its
    mandate kept, removed, rebound to another key, or changed after the customer signed it."""
    log = copy.deepcopy(LOG)
    checks = [e for e in log if e["event_type"] == "agent_identity"]
    tx = [e for e in log if e["event_type"] == "transaction"][-1]
    if verdicts is None:
        log = [e for e in log if e["event_type"] != "agent_identity"]
        tx = [e for e in log if e["event_type"] == "transaction"][-1]
    else:
        for event, verdict in zip(checks, verdicts, strict=True):
            check = event["agent_identity"]
            if verdict == "absent":
                check.update(signature="absent", key_thumbprint=None, failure_reason=None)
            elif verdict.startswith("failed:"):
                reason = verdict.split(":", 1)[1]
                check.update(signature="failed", key_thumbprint=A0007_KID, failure_reason=reason)
            if verdict != "verified":  # only a verified check names its agent
                event.pop("agent_id", None)
    if verdicts is None or verdicts[-1] != "verified":
        tx.pop("agent_id", None)
    if mandate == "none":
        tx.pop("agent_mandate", None)
    elif mandate == "other_key":
        tx["agent_mandate"] = signed({**tx["agent_mandate"], "agent_key_thumbprint": OTHER_KID})
    elif mandate == "forged":  # changed after the customer signed it: still a valid shape
        tx["agent_mandate"] = {**tx["agent_mandate"], "purpose_text": "changed after signing"}
    return log


def table_floor(verdicts: tuple[str, ...] | None, mandate: str, actor: str) -> str | None:
    """The p.14 table (and p.15's "agent acting with no mandate"), written out independently of
    the lane's code."""
    checks = list(verdicts or ())
    if any(v.startswith("failed:") for v in checks):
        return "block"
    if mandate == "forged" or mandate == "other_key":
        return "block"
    if mandate == "genuine":
        return "block" if not checks or "absent" in checks else None
    return "step_up" if checks or actor in AUTOMATED else None  # no mandate


def every_case():
    verdict_options = [None, *itertools.product(VERDICTS, repeat=2)]
    return itertools.product(verdict_options, MANDATES, CLASSES)


def test_every_row_of_the_table_gets_exactly_its_floor():
    wrong, cited_floors = [], set()
    for verdicts, mandate, actor in every_case():
        with mock.patch("engine.score.actor_estimate", actor_answer(actor)):
            decision = score(visit(verdicts, mandate), VIEW)
        assert decision_problems(decision) == [], (verdicts, mandate, actor)
        expected = table_floor(verdicts, mandate, actor)
        floor = decision["details"]["hard_floor"]
        if floor != expected:
            wrong.append((verdicts, mandate, actor, floor, expected))
        if expected is not None:
            assert STRICTNESS[decision["action"]] >= STRICTNESS[expected]
        cited_floors |= {i["code"] for i in decision["details"]["evidence"]} & FLOORED
    assert not wrong, f"{len(wrong)} cases, first: {wrong[:3]}"
    assert cited_floors == FLOORED  # every authenticity floor in the catalogue is reached here


def test_the_actor_class_alone_never_sets_more_than_a_step_up():
    # Fairness (p.14): with nothing wrong in the signatures or the mandate, the class can only
    # ask the person to confirm.
    for verdicts in [None, ("absent", "absent")]:
        for actor in CLASSES:
            with mock.patch("engine.score.actor_estimate", actor_answer(actor)):
                decision = score(visit(verdicts, "none"), VIEW)
            assert decision["details"]["hard_floor"] in (None, "step_up")


def test_an_earlier_failed_check_speaks_for_a_payment_whose_own_check_verified():
    # The race PLAN 2.11 asked about: a forged request interleaved with a genuine one.
    decision = score(visit(("failed:bad_signature", "verified"), "genuine"), VIEW)
    codes = {i["code"] for i in decision["details"]["evidence"]}
    assert "AGENT_SIGNATURE_INVALID" in codes and "AGENT_SIGNATURE_VERIFIED" not in codes
    assert decision["details"]["hard_floor"] == decision["action"] == "block"


def test_a_genuine_mandate_on_an_unsigned_request_is_a_stolen_mandate():
    # Whether the unsigned request came last or first (unsigned software holding a stolen
    # mandate, racing the owner's signed request: the independent review's case).
    for verdicts in [("verified", "absent"), ("absent", "verified")]:
        decision = score(visit(verdicts, "genuine"), VIEW)
        codes = {i["code"] for i in decision["details"]["evidence"]}
        assert {"AGENT_UNSIGNED", "AGENT_KEY_MISMATCH"} <= codes
        assert "AGENT_SIGNATURE_VERIFIED" not in codes
        assert decision["details"]["hard_floor"] == "block"


REGISTRY = {c["agent_id"]: c for c in json.loads(REGISTRY_FILE.read_text("utf-8"))}


def with_first_check_by(agent_id: str) -> list[dict]:
    """G02 with its first request signed by another registered agent's own key."""
    log = copy.deepcopy(LOG)
    first = next(e for e in log if e["event_type"] == "agent_identity")
    first["agent_identity"]["key_thumbprint"] = REGISTRY[agent_id]["keys"][0]["kid"]
    first["agent_id"] = agent_id
    return log


def test_a_second_agent_signing_in_the_same_visit_is_not_the_mandates_agent():
    # The review's case: A0008 signs one request with its own key, A0007 the payment's.
    decision = score(with_first_check_by("A0008"), VIEW)
    assert "AGENT_KEY_MISMATCH" in {i["code"] for i in decision["details"]["evidence"]}
    assert decision["details"]["hard_floor"] == "block"


def test_every_verified_check_in_the_visit_is_checked_in_the_registry():
    # The review's case: A0011 was revoked in the store before this visit; its check is not
    # the payment's own, and still blocks.
    assert REGISTRY["A0011"]["revoked_at"] < PAID_AT
    decision = score(with_first_check_by("A0011"), VIEW)
    assert "AGENT_REVOKED" in {i["code"] for i in decision["details"]["evidence"]}
    assert decision["details"]["hard_floor"] == "block"


CRAFTED = {  # checks the gateway never writes: each must count as a signature that fails
    "no details": None,
    "no verdict": {"key_thumbprint": A0007_KID, "failure_reason": None},
    "unknown verdict": {"signature": "trusted", "key_thumbprint": A0007_KID},
    "verified with no key": {"signature": "verified", "key_thumbprint": None},
    "a list as the reason": {"signature": "failed", "failure_reason": ["expired"]},
    "absent as the reason": {"signature": "failed", "failure_reason": "absent"},
}


def test_a_check_the_gateway_never_writes_never_verifies():
    # The review found a check with no details raised outside every lane, so a mandate breach
    # that should block became the service's 503 step-up. A breach is kept in every case here.
    for name, details in CRAFTED.items():
        log = copy.deepcopy(LOG)
        last = [e for e in log if e["event_type"] == "agent_identity"][-1]
        last.pop("agent_identity")
        if details is not None:
            last["agent_identity"] = details
        tx = [e for e in log if e["event_type"] == "transaction"][-1]
        tx["transaction"]["amount"] = tx["agent_mandate"]["max_amount_per_txn"] + 1.0
        decision = score(log, VIEW)
        codes = {i["code"] for i in decision["details"]["evidence"]}
        assert "AGENT_SIGNATURE_INVALID" in codes, name
        assert "MANDATE_AMOUNT_EXCEEDED" in codes, name
        assert decision["details"]["hard_floor"] == "block", name
        assert "authenticity" not in decision["details"]["degraded"], name


def test_an_authenticity_lane_that_breaks_still_blocks_a_signed_visit():
    # The same guard the authority lane has: a check that can't be carried out never verifies.
    broken = mock.patch("engine.lanes.registry_problem", side_effect=RuntimeError("store"))
    with broken:
        decision = score(visit(("verified", "verified"), "other_key"), VIEW)
        assert "authenticity" in decision["details"]["degraded"]
        assert "AGENT_SIGNATURE_INVALID" in {i["code"] for i in decision["details"]["evidence"]}
        assert decision["details"]["hard_floor"] == "block"
    # With no signed request and no mandate there is nothing to block: the degraded step-up.
    with mock.patch("engine.lanes.unsigned", side_effect=RuntimeError("bug")):
        decision = score(visit(None, "none"), VIEW)
    assert decision["details"]["hard_floor"] != "block"
    assert decision["details"]["action_candidates"]["degraded_floor"] == "step_up"


def test_an_actor_lane_over_its_budget_lends_no_class():
    # Its class isn't used (score.py), so it can't set the no-mandate floor; the degraded floor
    # still forces the same step-up.
    with mock.patch("engine.score.actor_estimate", actor_answer("llm_agent")):
        log = visit(None, "none")
        decision, _, _ = score_with_timings(log, VIEW, replay_overruns=["actor"])
    codes = {i["code"] for i in decision["details"]["evidence"]}
    assert "MANDATE_ABSENT" not in codes and "actor" in decision["details"]["degraded"]
    assert decision["details"]["hard_floor"] is None
    assert decision["details"]["action_candidates"]["degraded_floor"] == "step_up"


# --- the registry re-check at the decision moment (item 5; PLAN 2.11 from 1.8) ----------------
CARD = REGISTRY["A0007"]
PAID_AT = [e for e in LOG if e["event_type"] == "transaction"][-1]["timestamp_ms"]


def revoked_at(ms: int) -> list[Write]:
    card = {**CARD, "status": "revoked", "revoked_at": ms}
    return [Write(ms, "agent_registry", "A0007", si.CARD, "set", card, "test")]


def test_a_revocation_the_gateway_had_not_seen_still_blocks():
    # The bank's copy of the registry passed the key; the store knew of a revocation a minute
    # before the payment.
    decision = score(LOG, golden_view(FACTS, LOG, revoked_at(PAID_AT - 60_000)))
    evidence = {i["code"]: i for i in decision["details"]["evidence"]}
    assert "AGENT_REVOKED" in evidence and "AGENT_SIGNATURE_VERIFIED" not in evidence
    assert decision["details"]["hard_floor"] == "block"


def test_a_revocation_after_the_payment_never_shows():
    decision = score(LOG, golden_view(FACTS, LOG, revoked_at(PAID_AT + 60_000)))
    codes = {i["code"] for i in decision["details"]["evidence"]}
    assert "AGENT_SIGNATURE_VERIFIED" in codes and "AGENT_REVOKED" not in codes
    assert decision["details"]["hard_floor"] is None


def test_a_key_the_store_does_not_know_as_this_agents_blocks():
    for agent_id, kid in [("A0007", OTHER_KID), ("A0008", A0007_KID)]:
        log = copy.deepcopy(LOG)
        for e in log:
            if e["event_type"] == "agent_identity":
                e["agent_identity"]["key_thumbprint"] = kid
                e["agent_id"] = agent_id
        decision = score(log, VIEW)
        assert "AGENT_KEY_UNKNOWN" in {i["code"] for i in decision["details"]["evidence"]}
        assert decision["details"]["hard_floor"] == "block"


def test_a_key_dropped_from_the_agents_card_blocks():
    # A later version of the card no longer lists the key (a key retired part-way: 1.8).
    other = {"kty": "OKP", "crv": "Ed25519", "kid": OTHER_KID, "x": CARD["keys"][0]["x"]}
    card = {**CARD, "keys": [other]}
    retired = [Write(PAID_AT - 60_000, "agent_registry", "A0007", si.CARD, "set", card, "test")]
    decision = score(LOG, golden_view(FACTS, LOG, retired))
    assert "AGENT_KEY_UNKNOWN" in {i["code"] for i in decision["details"]["evidence"]}
