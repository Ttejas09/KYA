"""Chapter 2.12: what p_fraud = 0.5 does to a ₹1,840 bill while fusion is not built (read-only).

The books' own script. It calls our own expected_costs(), cost_optimal_action() and
trust_score() (common/decision_math.py) with p_fraud = 0.5, the value engine/score.py uses
until fusion exists, at goldens G01 and G02's amount (₹1,840). Then it walks p from 0.0001 to
0.9999 in steps of 0.0001 and prints where cost_optimal_action() changes its answer at ₹1,840:
the bands fusion would have to reach. Nothing is written anywhere.
"""

import sys

from common.decision_math import ACTIONS, cost_optimal_action, expected_costs, trust_score

sys.stdout.reconfigure(encoding="utf-8")
AMOUNT = 1840

print(f"at p = 0.5 (trust score {trust_score(0.5)}), A = ₹{AMOUNT:,}:")
costs = expected_costs(0.5, AMOUNT)
print("   " + "   ".join(f"{a} {costs[a]:.2f}" for a in ACTIONS))
print(f"   cheapest: {cost_optimal_action(0.5, AMOUNT)}")
print()
print(f"cost_optimal_action(p, {AMOUNT}) as p grows:")
previous = None
for step in range(1, 10_000):
    p = step / 10_000
    action = cost_optimal_action(p, AMOUNT)
    if action != previous:
        print(f"   from p = {p:.4f} (trust score {trust_score(p):>3}): {action}")
        previous = action
