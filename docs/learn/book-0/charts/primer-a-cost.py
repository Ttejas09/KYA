"""Primer chart: the expected cost of each action against the amount, at p_fraud = 0.5.

Computed by expected_costs() and cost_optimal_action() in common/decision_math.py at the pin
(not measured data). Both axes are logarithmic; the cheapest action at each amount is drawn
thick, and the three amounts where it changes are labelled.
"""

from chart_style import ACTIONS, INK, MUTED, chart_args, figure, require_pinned_tree, save

args = chart_args()
require_pinned_tree(args.pin)
from common.decision_math import cost_optimal_action, expected_costs  # noqa: E402

P = 0.5
amounts = [10 ** (i / 100) for i in range(0, 501)]  # ₹1 to ₹1,00,000
fig, ax = figure(150, 72)
for action, colour in ACTIONS.items():
    costs = [expected_costs(P, a)[action] for a in amounts]
    ax.plot(amounts, costs, color=colour, linewidth=0.8, alpha=0.55)
    # the same line, drawn thick only where this action is the cheapest
    thick = [
        expected_costs(P, a)[action] if cost_optimal_action(P, a) == action else float("nan")
        for a in amounts
    ]
    ax.plot(amounts, thick, color=colour, linewidth=2.4)
labels = {"allow": (2, 1.4), "step_up": (110, 16), "hold": (1100, 95), "block": (15000, 170)}
for action, (x, y) in labels.items():
    ax.text(x, y, action, color=ACTIONS[action], fontsize=7.5, fontweight="medium")
for amount, text in [(200 / 7, "₹28.57"), (650, "₹650"), (3500, "₹3,500")]:
    ax.axvline(amount, color=MUTED, linewidth=0.5, linestyle=(0, (2, 2)))
    ax.text(amount * 1.08, 1.2, text, color=INK, fontsize=7)
ax.set_xscale("log")
ax.set_yscale("log")
ax.set_xlim(1, 100000)
ax.set_ylim(1, 60000)
ax.set_xlabel("Amount A, rupees (log scale)")
ax.set_ylabel("Expected cost, rupees (log scale)")
save(fig, args.out)
