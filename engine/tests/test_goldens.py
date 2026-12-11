"""The 11 golden sessions through the scorer, with the state each one declares (store_facts).

What is checked now, before the actor models and fusion are trained: every decision passes the
decision contract; nothing in must_not_cite is ever cited; every must_cite code from a lane that
is built is cited; and where a rule floor decides (G04, G07), the action is exactly expected.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from common.agent_registry import read_registry
from common.contracts import decision_problems
from common.decision_math import STRICTNESS
from common.ed25519 import public_jwk, synthetic_key
from common.jwk import jwk_thumbprint
from engine import score
from engine.evidence import CATALOGUE

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = sorted((ROOT / "contracts" / "golden").glob("G*"))
REGISTRY = read_registry(ROOT / "data" / "state" / "agent_registry.json")
BUILT_LANES = {"authority", "authenticity", "allegiance", "context", "runtime"}
NOT_BUILT_CODES = {
    "GOAL_DRIFT",  # trained Markov and change-point models (PLAN 3.7-3.8)
    "GOAL_CONSISTENT",
    "HIJACK_MOMENT",
    "MANDATE_WITHIN_SCOPE",  # "every limit" includes period totals: the store's counters (2.6)
}


def golden_state(facts: dict) -> dict:
    """The state each golden declares, in the shape engine/lanes.py reads."""
    state = {"registry": REGISTRY, "customers": {}, "agents": {}, "payees": {}, "devices": {}}
    for key, fact in facts.items():
        if key.startswith("C"):
            jwk = public_jwk(synthetic_key(f"principal {key}"))
            if "device_key" in fact:  # the goldens record the key's thumbprint
                assert jwk_thumbprint(jwk) == fact["device_key"]
            median = {
                "utilities": fact.get("median_bill_inr"),
                "transfer": fact.get("median_transfer_inr"),
            }
            state["customers"][key] = {
                "device_keys": [jwk["x"]] if "device_key" in fact else [],
                "devices": set(fact["known_devices"]) if "known_devices" in fact else None,
                "billers": set(fact.get("registered_billers", [])),
                "median_inr": {k: v for k, v in median.items() if v},
                "balance_inr": fact.get("balance_inr", 93_629),
                "received_recent_inr": fact.get("received_last_50_min_inr", 0),
                "payers_recent": fact.get("distinct_payers_last_50_min", 0),
                "recent_minutes": 50,
            }
        elif key.startswith("A"):
            state["agents"][key] = {
                "sessions": fact.get("sessions", 1),
                "incidents": fact.get("incidents", 0),
            }
        elif key.startswith("dh_"):
            state["devices"][key] = fact
        else:
            state["payees"][key] = fact
    return state


def case(folder: Path):
    expected = json.loads((folder / "expected.json").read_text("utf-8"))
    log = json.loads((folder / "log.json").read_text("utf-8"))
    return expected, score(log, golden_state(expected.get("store_facts", {})))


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
