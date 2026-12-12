"""The decision contract (contracts/decision.schema.json + evidence.schema.json).

Each test breaks ONE design rule and checks that decision_problems() catches it. Together
they show that any decision the scorer emits can be audited mechanically against the design.
"""

from __future__ import annotations

import copy
import json

import pytest
from jsonschema import Draft202012Validator

from common.contracts import (
    CONTRACTS_DIR,
    DECISION_SCHEMA_FILE,
    EVIDENCE_SCHEMA_FILE,
    decision_problems,
    load_schema,
)
from common.decision_math import cost_optimal_action, expected_costs, strictest, trust_score
from common.reason_codes import format_inr, load_catalogue, render, render_code

LANES = ("actor", "authenticity", "authority", "allegiance", "context")
CATALOGUE = load_catalogue()


# --- A builder that makes a fully consistent decision, so each test can break one thing ---


def item(code, points, **params):
    """An evidence item exactly as the engine will make it: everything else from the catalogue."""
    entry = CATALOGUE["codes"][code]
    evidence = {
        "code": code,
        "lane": entry["lane"],
        "points": points,
        "available": True,
        "text": render_code(code, params),
        "event_ids": ["e001"],
        "min_action": entry.get("min_action"),
    }
    if params:
        evidence["params"] = params
    return evidence


def decision_line(action, costs):
    if action == "allow":
        params = {"allow": format_inr(costs["allow"]), "step_up": format_inr(costs["step_up"])}
        return render(CATALOGUE["decision_lines"]["ALLOW_CHEAPEST"], params)
    params = {
        "allow": format_inr(costs["allow"]),
        "chosen_cost": format_inr(costs[action]),
        "action_phrase": action.replace("_", "-"),
    }
    return render(CATALOGUE["decision_lines"]["COST_CHOICE"], params)


def make_decision(p_fraud, exposure, evidence, *, degraded=(), novelty_floor=None):
    evidence = sorted(evidence, key=lambda entry: -abs(entry["points"]))
    floors = [entry["min_action"] for entry in evidence if entry["min_action"]]
    rule_floor = strictest(*floors) if floors else None
    degraded_floor = "step_up" if degraded else None
    cost_optimal = cost_optimal_action(p_fraud, exposure)
    action = strictest(cost_optimal, rule_floor, novelty_floor, degraded_floor)
    shown = [entry for entry in evidence if action != "allow" or entry["points"] >= 0][:3]
    probabilities = {"human": 0.9, "scripted_bot": 0.05, "llm_agent": 0.05}
    return {
        "agent_class": "human",
        "agent_trust_score": trust_score(p_fraud),
        "action": action,
        "reason_codes": [entry["text"] for entry in shown],
        "scoring_latency_ms": 9.0,
        "details": {
            "p_fraud": p_fraud,
            "class_probabilities": probabilities,
            "novelty": 0.1,
            "segments": [{"from_ms": 1765600000000, "actor_class": "human"}],
            "scored_event_id": "e009",
            "exposure_inr": exposure,
            "exposure_basis": "amount",
            "expected_cost_inr": expected_costs(p_fraud, exposure),
            "action_candidates": {
                "cost_optimal": cost_optimal,
                "rule_floor": rule_floor,
                "novelty_floor": novelty_floor,
                "degraded_floor": degraded_floor,
            },
            "hard_floor": rule_floor,
            "decision_line": decision_line(action, expected_costs(p_fraud, exposure)),
            "counterfactual": None,
            "reason_code_ids": [entry["code"] for entry in shown],
            "evidence": evidence,
            "points": {"baseline": 0.0, "evidence_total": sum(e["points"] for e in evidence)},
            "lane_scores": {
                lane: None
                if lane in degraded
                else sum(e["points"] for e in evidence if e["lane"] == lane)
                for lane in LANES
            },
            "degraded": list(degraded),
            "agent_challenge": None,
            "input_sha256": "a" * 64,
            "versions": {
                "contract": "test",
                "engine": "test",
                "models": "test",
                "rules": "test",
                "catalogue": "test",
            },
        },
    }


@pytest.fixture
def allowed() -> dict:
    """A small bill to a saved payee: allowed."""
    evidence = [
        item("PAYEE_SAVED_BENEFICIARY", 8),
        item("KNOWN_DEVICE", 5),
        item("AMOUNT_TYPICAL", 4, category="electricity"),
        item("NEW_AGENT_FOR_CUSTOMER", -2),
    ]
    return make_decision(0.001, 1840, evidence)


@pytest.fixture
def example() -> dict:
    """The worked example: an injected agent pays an attacker ₹9,500 under a ₹5,000 mandate."""
    return json.loads((CONTRACTS_DIR / "examples" / "decision.example.json").read_text("utf-8"))


# --- Valid decisions -------------------------------------------------------------------------


@pytest.mark.parametrize("filename", [EVIDENCE_SCHEMA_FILE, DECISION_SCHEMA_FILE])
def test_schema_files_are_valid_json_schema(filename):
    Draft202012Validator.check_schema(load_schema(filename))


def test_the_example_decision_is_valid(example):
    assert decision_problems(example) == []


def test_a_consistent_allow_decision_is_valid(allowed):
    assert allowed["action"] == "allow"
    assert decision_problems(allowed) == []


# --- The score and the costs follow from p_fraud ----------------------------------------------


def test_score_must_follow_from_p_fraud(example):
    example["agent_trust_score"] += 3
    assert decision_problems(example)


def test_the_designs_own_sample_numbers_would_be_rejected(example):
    """Design p.12 pairs p_fraud 0.93 with score 28; the formula says 31."""
    example["details"]["p_fraud"] = 0.93
    assert example["agent_trust_score"] == 28
    assert any("agent_trust_score" in problem for problem in decision_problems(example))


def test_costs_must_follow_the_brief_matrix(example):
    example["details"]["expected_cost_inr"]["block"] = 0.0
    assert decision_problems(example)


# --- The final action is the strictest of four ---------------------------------------------


def test_action_must_be_the_strictest_candidate(example):
    example["action"] = "hold"  # the mandate rule says block
    assert decision_problems(example)


def test_cost_optimal_must_really_be_the_cheapest(example):
    example["details"]["action_candidates"]["cost_optimal"] = "step_up"
    assert decision_problems(example)


def test_hard_floor_is_the_rule_floor(example):
    example["details"]["hard_floor"] = "hold"
    assert decision_problems(example)


def test_rule_floor_comes_from_the_ledger(example):
    for entry in example["details"]["evidence"]:
        entry["min_action"] = None  # no rule evidence left, so the floor must be None
    assert decision_problems(example)


def test_only_authority_and_authenticity_can_set_a_floor(example):
    example["details"]["evidence"][2]["min_action"] = "block"  # the allegiance item
    assert decision_problems(example)


def test_degraded_forces_a_step_up(allowed):
    degraded = make_decision(0.001, 1840, allowed["details"]["evidence"], degraded=["context"])
    assert degraded["action"] == "step_up"
    assert decision_problems(degraded) == []
    degraded["details"]["action_candidates"]["degraded_floor"] = None
    assert decision_problems(degraded)


def test_a_component_not_built_yet_is_listed_as_degraded_and_forces_a_step_up(allowed):
    """Contract 1.17.0: until the novelty score exists (PLAN 3.3) it is reported as unavailable,
    never claimed as measured; an unknown component is not one the schema accepts."""
    degraded = make_decision(0.001, 1840, allowed["details"]["evidence"], degraded=["novelty"])
    assert degraded["action"] == "step_up"
    assert decision_problems(degraded) == []
    degraded["details"]["degraded"] = ["probes"]
    assert decision_problems(degraded)


def test_a_degraded_lane_has_no_score(allowed):
    degraded = make_decision(0.001, 1840, allowed["details"]["evidence"], degraded=["context"])
    degraded["details"]["lane_scores"]["context"] = 9.0
    assert decision_problems(degraded)


def test_novelty_floor_can_only_tighten(allowed):
    novel = make_decision(0.001, 1840, allowed["details"]["evidence"], novelty_floor="step_up")
    assert novel["action"] == "step_up"
    assert decision_problems(novel) == []


# --- The ledger adds up ---------------------------------------------------------------------


def test_evidence_is_ranked_by_size(example):
    example["details"]["evidence"].reverse()
    assert decision_problems(example)


def test_lane_scores_are_sums_of_their_evidence(example):
    example["details"]["lane_scores"]["authority"] = -10
    assert decision_problems(example)


def test_evidence_total_is_the_sum_of_the_ledger(example):
    example["details"]["points"]["evidence_total"] = 0
    assert decision_problems(example)


def test_unavailable_evidence_is_worth_zero(example):
    example["details"]["evidence"][-1]["points"] = 2  # NAME_LOOKUP_UNAVAILABLE
    assert decision_problems(example)


# --- Every reason shown is backed by the ledger ----------------------------------------------


def test_a_free_written_reason_is_rejected(example):
    example["reason_codes"][0] = "Looks dodgy to me"
    assert decision_problems(example)


def test_a_reason_must_exist_in_the_ledger(example):
    example["details"]["reason_code_ids"][0] = "SOMETHING_ELSE"
    assert decision_problems(example)


def test_at_least_three_reasons(example):
    example["reason_codes"] = example["reason_codes"][:2]
    example["details"]["reason_code_ids"] = example["details"]["reason_code_ids"][:2]
    assert decision_problems(example)


def test_an_allow_decision_does_not_list_risks_as_its_reasons(allowed):
    risky = next(e for e in allowed["details"]["evidence"] if e["points"] < 0)
    allowed["reason_codes"][-1] = risky["text"]
    allowed["details"]["reason_code_ids"][-1] = risky["code"]
    assert decision_problems(allowed)


# --- Class and challenge ----------------------------------------------------------------------


def test_class_probabilities_add_up_to_one(example):
    example["details"]["class_probabilities"]["human"] = 0.5
    assert decision_problems(example)


def test_single_segment_class_is_the_most_likely_class(example):
    example["agent_class"] = "scripted_bot"
    assert decision_problems(example)


def test_mixed_session_takes_the_non_human_class(example):
    details = example["details"]
    details["segments"] = [
        {"from_ms": 1765600000000, "actor_class": "human"},
        {"from_ms": 1765600040000, "actor_class": "llm_agent"},
    ]
    assert decision_problems(example) == []
    example["agent_class"] = "human"
    assert decision_problems(example)


def test_an_agent_challenge_comes_with_a_step_up(example):
    example["details"]["agent_challenge"] = {"challenge_id": "ch1", "payee_id": "upi:x@okfake"}
    assert decision_problems(example)  # the example blocks, so no challenge may be issued


def test_unknown_fields_are_rejected(example):
    bad = copy.deepcopy(example)
    bad["confidence"] = "high"
    assert decision_problems(bad)


# --- Every sentence comes from the reason-code catalogue (design p.21) ------------------------


def test_an_evidence_code_must_be_in_the_catalogue(allowed):
    allowed["details"]["evidence"][0]["code"] = "I_MADE_THIS_UP"
    assert decision_problems(allowed)


def test_a_risk_can_never_make_a_payment_look_safer(example):
    """The design's monotone constraint (p.19), checked on every decision."""
    risk = example["details"]["evidence"][0]  # MANDATE_AMOUNT_EXCEEDED
    risk["points"] = abs(risk["points"])
    assert any("can't add points" in problem for problem in decision_problems(example))


def test_a_rule_carries_the_designs_minimum_action(example):
    example["details"]["evidence"][0]["min_action"] = "hold"  # the design's table says block
    assert decision_problems(example)


def test_evidence_text_is_the_catalogue_sentence_with_its_params(example):
    example["details"]["evidence"][0]["params"]["limit"] = "50,000"  # text no longer matches
    assert decision_problems(example)


def test_decision_line_must_come_from_the_catalogue(example):
    example["details"]["decision_line"] = "Blocked because it felt wrong"
    assert decision_problems(example)


def test_counterfactual_must_come_from_the_catalogue(example):
    example["details"]["counterfactual"] = "Try again later"
    assert decision_problems(example)


def test_a_signups_cost_optimal_action_stops_at_hold():
    """Contract 1.18.0: the same p and exposure block a login but only hold a sign-up."""
    from common.decision_math import cost_optimal_action

    assert cost_optimal_action(0.5, 93_629) == "block"
    assert cost_optimal_action(0.5, 93_629, "signup_default") == "hold"
    assert cost_optimal_action(0.01, 93_629, "signup_default") == cost_optimal_action(0.01, 93_629)
