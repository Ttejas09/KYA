"""The shared decision maths (common/decision_math.py), checked against design p.19-20."""

from __future__ import annotations

import pytest

from common.decision_math import (
    cost_optimal_action,
    expected_costs,
    strictest,
    trust_score,
)

# --- Trust score -------------------------------------------------------------------------


@pytest.mark.parametrize("p_fraud, score", [(0.5, 50), (0.05, 71), (0.01, 83), (0.95, 29)])
def test_trust_score_matches_the_designs_worked_examples(p_fraud, score):
    """Design p.20: 'A fraud probability of 50% scores 50, 5% scores 71, 1% 83 and 95% 29.'"""
    assert trust_score(p_fraud) == score


def test_every_5_points_doubles_the_odds():
    # Odds legitimate:fraud of 1:1, 2:1, 4:1 and 8:1 give 50, 55, 60 and 65.
    for doublings, odds in enumerate([1, 2, 4, 8]):
        assert trust_score(1 / (1 + odds)) == 50 + 5 * doublings


@pytest.mark.parametrize("p_fraud, score", [(0.0, 100), (1.0, 0), (1e-12, 100), (1 - 1e-12, 0)])
def test_trust_score_is_clamped_to_0_100(p_fraud, score):
    assert trust_score(p_fraud) == score


def test_design_sample_output_numbers_do_not_match_the_formula():
    """Design p.12's sample output pairs p_fraud 0.93 with score 28, but the formula gives 31.
    Our decision contract checks this, so our own example uses consistent numbers."""
    assert trust_score(0.93) == 31


# --- Expected cost (brief p.6 matrix) -----------------------------------------------------


def test_expected_costs_follow_the_brief_matrix():
    costs = expected_costs(p_fraud=0.5, exposure=1000)
    assert costs == {"allow": 500.0, "step_up": 160.0, "hold": 125.0, "block": 250.0}


# Design p.20's table: (amount, boundary between two actions, printed value of the boundary).
# Each boundary is where two actions cost the same; solving the cost formulas gives:
#   allow | step_up : p = 20 / (0.7A + 20)
#   step_up | hold  : p = 130 / (0.2A + 130)
#   hold | block    : p = 350 / (0.1A + 350)
THRESHOLD_TABLE = [
    (2_400, "allow", "step_up", 0.012),
    (2_400, "step_up", "hold", 0.21),
    (2_400, "hold", "block", 0.59),
    (4_800, "allow", "step_up", 0.006),
    (4_800, "step_up", "hold", 0.12),
    (4_800, "hold", "block", 0.42),
    (48_000, "allow", "step_up", 0.0006),
    (48_000, "step_up", "hold", 0.013),
    (48_000, "hold", "block", 0.068),
]


def boundary(amount: float, lower: str) -> float:
    if lower == "allow":
        return 20 / (0.7 * amount + 20)
    if lower == "step_up":
        return 130 / (0.2 * amount + 130)
    return 350 / (0.1 * amount + 350)


@pytest.mark.parametrize("amount, lower, upper, printed", THRESHOLD_TABLE)
def test_reproduces_the_designs_threshold_table(amount, lower, upper, printed):
    p_star = boundary(amount, lower)
    assert p_star == pytest.approx(printed, rel=0.05)  # the design's printed (rounded) value
    assert cost_optimal_action(p_star * 0.99, amount) == lower  # just below: the milder action
    assert cost_optimal_action(p_star * 1.01, amount) == upper  # just above: the stricter one


def test_same_risk_different_amounts_different_actions():
    """The point of cost-based decisions: 2% risk is fine on a small bill, not on a big transfer."""
    assert cost_optimal_action(0.02, 200) == "allow"
    assert cost_optimal_action(0.02, 48_000) == "hold"


def test_on_an_exact_tie_the_stricter_action_wins():
    # Certain fraud with nothing at stake: every action costs 0, so fail safe and block.
    assert cost_optimal_action(1.0, 0) == "block"


@pytest.mark.parametrize("p_fraud, exposure", [(-0.1, 100), (1.1, 100), (0.5, -1)])
def test_rejects_impossible_inputs(p_fraud, exposure):
    with pytest.raises(ValueError):
        expected_costs(p_fraud, exposure)


# --- The strictest of ----------------------------------------------------------------------


def test_strictest_ignores_candidates_that_do_not_apply():
    assert strictest("allow", None, "step_up", None) == "step_up"
    assert strictest("hold", "block") == "block"
    with pytest.raises(ValueError):
        strictest(None, None)
