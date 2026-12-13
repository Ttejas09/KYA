"""Our own expected_costs() and cost_optimal_action() (common/decision_math.py) at p = 0.5.

The books' own script, read-only. Part 1 prints the four costs and the cheapest action for a few
amounts. Part 2 finds the amounts where two neighbouring actions cost the same, solved from the
module's own cost matrix (COST_IF_LEGITIMATE, SHARE_LOST_IF_FRAUD), then asks
cost_optimal_action() just below each one and exactly at it. Nothing is written anywhere.
"""

import sys
from itertools import pairwise

from common.decision_math import (
    ACTIONS,
    COST_IF_LEGITIMATE,
    SHARE_LOST_IF_FRAUD,
    cost_optimal_action,
    expected_costs,
)

sys.stdout.reconfigure(encoding="utf-8")
P = 0.5

print(f"expected_costs({P}, A) in rupees, and cost_optimal_action({P}, A)")
print(f"{'A':>7}" + "".join(f"{a:>10}" for a in ACTIONS) + "  cheapest")
for amount in [20, 500, 1840, 4750]:
    costs = expected_costs(P, amount)
    row = "".join(f"{costs[a]:10.2f}" for a in ACTIONS)
    print(f"{amount:>7}{row}  {cost_optimal_action(P, amount)}")

print()
print(f"where two neighbouring actions cost the same, at p = {P}")
for milder, stricter in pairwise(ACTIONS):
    # (1-p) L_m + p S_m A = (1-p) L_s + p S_s A, solved for A
    gap_if_legitimate = COST_IF_LEGITIMATE[stricter] - COST_IF_LEGITIMATE[milder]
    gap_if_fraud = SHARE_LOST_IF_FRAUD[milder] - SHARE_LOST_IF_FRAUD[stricter]
    crossover = (1 - P) * gap_if_legitimate / (P * gap_if_fraud)
    below = cost_optimal_action(P, crossover - 1)
    at = cost_optimal_action(P, crossover)
    costs = expected_costs(P, crossover)
    tie = "a tie" if costs[milder] == costs[stricter] else "not an exact tie"
    print(f"  {milder} | {stricter}: A = {crossover:.4f}  (A - 1 -> {below}; at A -> {at}, {tie})")
