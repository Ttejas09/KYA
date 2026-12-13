"""Book 1, chapter 1.12: PaySim's TRANSFER percentiles, and where the 41% came from.

The 101 percentiles are simulation/principals/paysim_profile.json (amounts.TRANSFER) at the
pin. The drawn mean is our own drawn_mean() in simulation/principals/rupees.py, computed at
the pin (not measured): the mean of draws that read the table by straight lines.
"""

from chart_style import (
    INK,
    JADE,
    MUTED,
    SUBTLE,
    chart_args,
    figure,
    git_json,
    require_pinned_tree,
    save,
)

args = chart_args()
require_pinned_tree(args.pin)
from simulation.principals.rupees import drawn_mean, paysim_percentiles  # noqa: E402

shape = git_json(args.pin, "simulation/principals/paysim_profile.json")["amounts"]["TRANSFER"]
table = shape["percentiles"]
assert tuple(table) == paysim_percentiles("TRANSFER")
data_mean, drawn = shape["mean"], drawn_mean(paysim_percentiles("TRANSFER"))
last = (table[99] + table[100]) / 2 / 100  # the top segment's share of the drawn mean

fig, ax = figure(158, 66)
ax.set_yscale("log")
ax.plot(range(100), table[:100], color=JADE, linewidth=1.4)
ax.plot([99, 100], table[99:101], color=INK, linewidth=2.2)
ax.set_xlim(0, 104)
ax.set_ylim(1, 3e8)
ax.set_xlabel("Percentile of legitimate TRANSFER rows (0 = smallest, 100 = largest)")
ax.set_ylabel("Amount, PaySim units (log scale)")
for value, label, dy in (
    (data_mean, f"data mean {data_mean:,.2f}", -11),
    (drawn, f"mean of the straight-line draws {drawn:,.2f}", 4),
):
    ax.axhline(value, color=SUBTLE, linewidth=0.7, linestyle=(0, (3, 2)))
    ax.annotate(label, (2, value), xytext=(0, dy), textcoords="offset points", fontsize=7.5,
                color=INK)  # fmt: skip
ax.annotate(
    f"99th to 100th: {table[99]:,.0f} to {table[100]:,.2f}\n"
    f"its middle, ÷ 100, adds {last:,.2f} to the drawn mean",
    (100, table[100]),
    xytext=(-12, -2),
    textcoords="offset points",
    ha="right",
    va="center",
    fontsize=7.5,
    color=INK,
)
median = f"median {table[50]:,.2f}"
ax.annotate(median, (50, table[50]), xytext=(4, -12), textcoords="offset points",
            fontsize=7, color=MUTED)  # fmt: skip
save(fig, args.out)
