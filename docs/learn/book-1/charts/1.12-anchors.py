"""Book 1, chapter 1.12: the five rupee anchors, one per kind of payment.

Each bar is rupee_average() in simulation/principals/rupees.py at the pin: the official
FY2024-25 value / count that the file quotes (computed by our code, not measured).
"""

from chart_style import INK, JADE, MUTED, chart_args, figure, require_pinned_tree, save

args = chart_args()
require_pinned_tree(args.pin)
from simulation.principals.rupees import KINDS, rupee_average  # noqa: E402

LABELS = {
    "upi_p2p": "UPI, person to person",
    "upi_p2m": "UPI, person to merchant",
    "imps": "IMPS",
    "neft": "NEFT",
    "bbps": "BBPS bills",
}
order = sorted(KINDS, key=rupee_average)
fig, ax = figure(150, 44)
ax.grid(axis="y", visible=False)
for row, kind in enumerate(order):
    value = rupee_average(kind)
    ax.barh(row, value, height=0.55, color=JADE)
    ax.annotate(f"₹{value:,.2f}", (value, row), xytext=(4, 0), textcoords="offset points",
                va="center", fontsize=7.5, color=INK)  # fmt: skip
ax.set_yticks(range(len(order)))
ax.set_yticklabels([f"{LABELS[k]}  ({KINDS[k].paysim_type} shape)" for k in order])
ax.set_xlim(0, 54_000)
ax.set_xlabel("Official average per payment, FY2024-25 (rupees) = value ÷ count")
ax.xaxis.set_major_formatter(lambda x, _: f"{x:,.0f}")
ax.tick_params(axis="y", labelcolor=MUTED)
save(fig, args.out)
