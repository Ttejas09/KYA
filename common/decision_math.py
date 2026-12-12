"""The decision maths every part of KYA shares (design p.19-20, brief p.6).

- The brief's cost matrix, and the expected cost of each action.
- The cheapest action.
- "The strictest of": how rule floors can only make an action stricter.
- The trust score.

It lives in common/ because three areas must use exactly the same numbers: the engine decides
with it, the evaluation measures cost with it, and the contract validator checks every
decision with it.
"""

from __future__ import annotations

import math

ACTIONS = ("allow", "step_up", "hold", "block")  # least strict first
STRICTNESS = {action: rank for rank, action in enumerate(ACTIONS)}

# The brief's default cost matrix (brief p.6).
COST_IF_LEGITIMATE = {"allow": 0.0, "step_up": 20.0, "hold": 150.0, "block": 500.0}  # rupees
SHARE_LOST_IF_FRAUD = {"allow": 1.0, "step_up": 0.3, "hold": 0.1, "block": 0.0}  # of the amount


def _check(p_fraud: float, exposure: float = 0.0) -> None:
    if not 0.0 <= p_fraud <= 1.0:
        raise ValueError(f"p_fraud must be between 0 and 1, got {p_fraud}")
    if exposure < 0:
        raise ValueError(f"exposure can't be negative, got {exposure}")


def expected_costs(p_fraud: float, exposure: float) -> dict[str, float]:
    """Expected cost of each action, in rupees (design p.20).

    cost = (chance it's genuine) x (friction cost) + (chance it's fraud) x (share lost) x amount
        allow   = p*A
        step_up = 20(1-p) + 0.3*p*A
        hold    = 150(1-p) + 0.1*p*A
        block   = 500(1-p)
    """
    _check(p_fraud, exposure)
    return {
        action: (1 - p_fraud) * COST_IF_LEGITIMATE[action]
        + p_fraud * SHARE_LOST_IF_FRAUD[action] * exposure
        for action in ACTIONS
    }


# A sign-up moves no money, and fusion can't score one yet (3 legitimate sign-ups recorded, none
# in validation): at p 0.5 and the ₹93,629 sign-up exposure the cost matrix would block every
# genuine person opening an account. So the cost-optimal action of a sign-up stops at hold
# (the lead, option b, 2026-12-12; contract 1.18.0). Rule floors still apply in full.
SIGNUP_EXPOSURE_BASIS = "signup_default"
SIGNUP_COST_CEILING = "hold"


def cost_optimal_action(p_fraud: float, exposure: float, exposure_basis: str | None = None) -> str:
    """The cheapest action. On an exact tie, the stricter one (when in doubt, fail safe). For a
    sign-up, never stricter than SIGNUP_COST_CEILING."""
    costs = expected_costs(p_fraud, exposure)
    best = min(ACTIONS, key=lambda action: (costs[action], -STRICTNESS[action]))
    if (
        exposure_basis == SIGNUP_EXPOSURE_BASIS
        and STRICTNESS[best] > STRICTNESS[SIGNUP_COST_CEILING]
    ):
        return SIGNUP_COST_CEILING
    return best


def strictest(*actions: str | None) -> str:
    """The strictest of the given actions, ignoring None (a candidate that doesn't apply)."""
    present = [action for action in actions if action is not None]
    if not present:
        raise ValueError("strictest() needs at least one action")
    return max(present, key=STRICTNESS.__getitem__)


def trust_score(p_fraud: float) -> int:
    """score = clamp(round(50 + 5 * log2((1 - p) / p)), 0, 100), halves rounded up.

    Every 5 points doubles the odds that the action is legitimate: 50 means even odds,
    55 means 2:1, 60 means 4:1 (design p.19-20).
    """
    _check(p_fraud)
    if p_fraud == 0.0:
        return 100
    if p_fraud == 1.0:
        return 0
    raw = 50 + 5 * math.log2((1 - p_fraud) / p_fraud)
    return max(0, min(100, math.floor(raw + 0.5)))
