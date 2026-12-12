"""The 11 golden sessions through the scorer, with the state each one declares (store_facts),
read through a real state store as of each golden's decision moment (golden_store.py).

What is checked now, before the actor models and fusion are trained: every decision passes the
decision contract; nothing in must_not_cite is ever cited; every must_cite code from a lane that
is built is cited; and where a rule floor decides (G04, G07), the action is exactly expected.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from common.contracts import decision_problems
from common.decision_math import STRICTNESS
from engine import score
from engine.actor_model import actor_estimate
from engine.evidence import CATALOGUE
from engine.score import decision_point
from engine.tests.golden_store import golden_view

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = sorted((ROOT / "contracts" / "golden").glob("G*"))
BUILT_LANES = {"authority", "authenticity", "allegiance", "context", "runtime"}
BUILT_ACTOR_CODES = {"LOGIN_FAILURE_BURST", "SCRAPING_PATTERN"}  # engine/bot_patterns.py (2.12)
NOT_BUILT_CODES = {
    "GOAL_DRIFT",  # trained Markov and change-point models (PLAN 3.7-3.8)
    "GOAL_CONSISTENT",
    "HIJACK_MOMENT",
    "MANDATE_WITHIN_SCOPE",  # "every limit" includes period totals: the store's counters (2.6)
}


def case(folder: Path):
    expected = json.loads((folder / "expected.json").read_text("utf-8"))
    log = json.loads((folder / "log.json").read_text("utf-8"))
    return expected, score(log, golden_view(expected.get("store_facts", {}), log))


# Bot-only sessions with no payment: before the actor lane (model A, PLAN 2.8) they had fewer
# than 3 honest reasons and the scorer refused them; now the actor lane's findings decide them.
BOT_ONLY = ("G08", "G11")


@pytest.mark.parametrize("folder", GOLDEN, ids=lambda f: f.name[:3])
def test_every_golden_decision_keeps_the_contract_and_cites_what_it_must(folder):
    expected, decision = case(folder)
    assert decision_problems(decision) == []
    cited = {i["code"] for i in decision["details"]["evidence"]}
    assert not cited & set(expected["must_not_cite"])
    built = {
        c
        for c in expected["must_cite"]
        if CATALOGUE["codes"][c]["lane"] in BUILT_LANES or c in BUILT_ACTOR_CODES
    }
    assert built - NOT_BUILT_CODES <= cited, sorted(built - NOT_BUILT_CODES - cited)
    assert STRICTNESS[decision["action"]] >= STRICTNESS["step_up"]  # degraded: never allow yet


@pytest.mark.parametrize("folder", GOLDEN, ids=lambda f: f.name[:3])
def test_every_golden_is_at_least_as_strict_as_it_must_be(folder):
    """With fusion (PLAN 2.12) every golden reaches its min_action. Its max_action waits for
    the novelty score (3.3): until then every decision is at least a step-up."""
    expected, decision = case(folder)
    assert STRICTNESS[decision["action"]] >= STRICTNESS[expected["min_action"]]


@pytest.mark.parametrize("golden_id", ["G04", "G07"])
def test_rule_floors_block_the_mandate_breaches(golden_id):
    folder = next(f for f in GOLDEN if f.name.startswith(golden_id))
    expected, decision = case(folder)
    assert decision["action"] == expected["min_action"] == "block"
    assert decision["details"]["hard_floor"] == "block"


@pytest.mark.parametrize("golden_id", BOT_ONLY)
def test_bot_only_sessions_are_decided_on_the_actor_lanes_findings(golden_id):
    folder = next(f for f in GOLDEN if f.name.startswith(golden_id))
    expected, decision = case(folder)
    assert decision_problems(decision) == []
    assert "ACTOR_SCRIPTED_BOT" in decision["details"]["reason_code_ids"]
    assert STRICTNESS[decision["action"]] >= STRICTNESS[expected["min_action"]]


@pytest.mark.parametrize("folder", GOLDEN, ids=lambda f: f.name[:3])
def test_model_a_names_every_goldens_actor(folder):
    """A regression check on trained model A: each golden's class, as its script says."""
    log = json.loads((folder / "log.json").read_text("utf-8"))
    expected = json.loads((folder / "expected.json").read_text("utf-8"))
    estimate = actor_estimate(decision_point(log), model_b=None)
    assert estimate.agent_class == expected["agent_class"]
    probabilities = estimate.probabilities
    assert max(probabilities, key=probabilities.__getitem__) == expected["agent_class"]


@pytest.mark.parametrize("folder", GOLDEN, ids=lambda f: f.name[:3])
def test_the_engines_actor_class_is_right_or_the_session_is_novel(folder):
    """With models A and B in the engine: each golden is named as its script says, or the
    novelty score flags it and the novelty floor steps it up. G10's hand-written telemetry
    (clicks exactly at a target's centre, no mouse samples) is unlike any recording; model B
    calls it an agent and novelty flags it (0.98): that is what the floor is for (p.13)."""
    expected, decision = case(folder)
    details = decision["details"]
    assert "actor" not in details["degraded"] and "novelty" not in details["degraded"]
    if decision["agent_class"] != expected["agent_class"]:
        assert details["action_candidates"]["novelty_floor"] == "step_up"
        assert "NOVEL_SESSION" in {i["code"] for i in details["evidence"]}
