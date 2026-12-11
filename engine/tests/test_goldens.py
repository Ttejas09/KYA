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
from engine.evidence import CATALOGUE
from engine.tests.golden_store import golden_view

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = sorted((ROOT / "contracts" / "golden").glob("G*"))
BUILT_LANES = {"authority", "authenticity", "allegiance", "context", "runtime"}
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


# Bot-only sessions with no payment: every reason they need comes from the actor lane
# (LOGIN_FAILURE_BURST, SCRAPING_PATTERN ...), which is trained on recorded sessions (PLAN 2.7).
NEEDS_ACTOR_LANE = ("G08", "G11")
SCORED_NOW = [f for f in GOLDEN if not f.name.startswith(NEEDS_ACTOR_LANE)]


@pytest.mark.parametrize("folder", SCORED_NOW, ids=lambda f: f.name[:3])
def test_every_golden_decision_keeps_the_contract_and_cites_what_it_must(folder):
    expected, decision = case(folder)
    assert decision_problems(decision) == []
    cited = {i["code"] for i in decision["details"]["evidence"]}
    assert not cited & set(expected["must_not_cite"])
    built = {c for c in expected["must_cite"] if CATALOGUE["codes"][c]["lane"] in BUILT_LANES}
    assert built - NOT_BUILT_CODES <= cited, sorted(built - NOT_BUILT_CODES - cited)
    assert STRICTNESS[decision["action"]] >= STRICTNESS["step_up"]  # degraded: never allow yet


@pytest.mark.parametrize("golden_id", ["G04", "G07"])
def test_rule_floors_block_the_mandate_breaches(golden_id):
    folder = next(f for f in GOLDEN if f.name.startswith(golden_id))
    expected, decision = case(folder)
    assert decision["action"] == expected["min_action"] == "block"
    assert decision["details"]["hard_floor"] == "block"


@pytest.mark.parametrize("golden_id", NEEDS_ACTOR_LANE)
def test_bot_only_sessions_refuse_to_decide_on_fewer_than_three_reasons(golden_id):
    """Until the actor lane exists, these can't have 3 honest reasons, so the scorer refuses
    (the service then answers an error, and the bank fails safe) instead of inventing some."""
    folder = next(f for f in GOLDEN if f.name.startswith(golden_id))
    with pytest.raises(ValueError, match="fewer than 3 reasons"):
        case(folder)
