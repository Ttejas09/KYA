"""The strictest of four, on our real decision maths. The books' own script, read-only.

Each case gives the four candidates the engine compares (engine/score.py): the cost-optimal
action from p_fraud and the amount, the rule floor, the novelty floor and the degraded floor.
The p_fraud values are made up to show the rule; the functions are common/decision_math.py's.
"""

import sys

from common.decision_math import cost_optimal_action, strictest

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

CASES = [
    # (what happens, p_fraud, amount in rupees, rule floor, novelty floor, degraded floor)
    ("a confident model, a mandate breach", 0.01, 1_840, "block", None, None),
    ("a confident model, a new kind of session", 0.01, 1_840, None, "step_up", None),
    ("a worried model, no rule fires", 0.95, 25_000, None, None, None),
    ("today at the pin: p = 0.5", 0.5, 1_840, None, "step_up", "step_up"),
]

for what, p, amount, rule, novelty, degraded in CASES:
    cost = cost_optimal_action(p, amount)
    final = strictest(cost, rule, novelty, degraded)
    print(f"{what}: p={p}, ₹{amount:,}")
    print(f"  cost-optimal {cost}, rule {rule}, novelty {novelty}, degraded {degraded}")
    print(f"  -> {final}")
