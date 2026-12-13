"""Chapter 2.12: the expected cost of each action against the amount at risk, at p_fraud = 0.5.

p = 0.5 is what engine/score.py uses while fusion (PLAN 2.12) is not built. Each line is our own
expected_costs() (common/decision_math.py) at the pinned commit, computed, not measured. The
cheapest action at each amount is drawn thick. The books' own chart.
"""

from chart_style import ACTIONS, INK, MUTED, SUBTLE, chart_args, figure, require_pinned_tree, save

args = chart_args()
require_pinned_tree(args.pin)
from itertools import pairwise  # noqa: E402

from common import decision_math as dm  # noqa: E402

P = 0.5
amounts = [10 * 1.02**i for i in range(0, 470)]  # ₹10 to about ₹110,000, evenly on a log axis
fig, ax = figure(150, 78)
for action, colour in ACTIONS.items():
    costs = [dm.expected_costs(P, a)[action] for a in amounts]
    ax.plot(amounts, costs, color=colour, linewidth=0.9, alpha=0.55)
    cheapest = [
        c if dm.cost_optimal_action(P, a) == action else None
        for a, c in zip(amounts, costs, strict=True)
    ]
    ax.plot(amounts, cheapest, color=colour, linewidth=2.6)
    ax.annotate(
        action,
        (amounts[-1], costs[-1]),
        xytext=(4, 0),
        textcoords="offset points",
        va="center",
        color=INK,
        fontsize=7.5,
    )
for milder, stricter in pairwise(dm.ACTIONS):
    # where the two neighbours cost the same: (1-p) L_m + p S_m A = (1-p) L_s + p S_s A
    gap_if_legitimate = dm.COST_IF_LEGITIMATE[stricter] - dm.COST_IF_LEGITIMATE[milder]
    gap_if_fraud = dm.SHARE_LOST_IF_FRAUD[milder] - dm.SHARE_LOST_IF_FRAUD[stricter]
    crossing = (1 - P) * gap_if_legitimate / (P * gap_if_fraud)
    words = f"₹{crossing:,.2f}".replace(".00", "")
    ax.axvline(crossing, color=SUBTLE, linewidth=0.6, linestyle=(0, (2, 2)))
    ax.text(crossing * 1.06, 2.2, words, color=MUTED, fontsize=7)
g = dm.expected_costs(P, 1840)["hold"]
ax.plot([1840], [g], marker="o", markersize=4.5, color=ACTIONS["hold"], markeredgecolor="white")
ax.annotate(
    "G01, G02: ₹1,840,\nhold is cheapest",
    (1840, g),
    xytext=(-8, 16),
    textcoords="offset points",
    ha="right",
    color=INK,
    fontsize=7.5,
)
ax.set_xscale("log")
ax.set_yscale("log")
ax.set_xlim(10, 110_000)
ax.set_ylim(2, 80_000)
ax.set_xlabel("Amount at risk A (₹, log scale)")
ax.set_ylabel("Expected cost (₹, log scale)")
save(fig, args.out)
