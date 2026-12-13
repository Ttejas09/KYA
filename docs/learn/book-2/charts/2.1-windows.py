"""Chapter 2.1: the runs' simulated timeline and its three windows (the dataset's splits).

The window dates come from simulation/orchestrator/plan.py (WINDOWS, window_bounds) at the pin,
and the shares from schedule.py (WINDOW_SHARE). Computed by our code at the pinned commit, not
measured. Neutral greys only: colour in the books means a lane or an action.
"""

from chart_style import INK, LINE, MUTED, SUBTLE, chart_args, figure, require_pinned_tree, save

args = chart_args()
require_pinned_tree(args.pin)
from simulation.orchestrator.plan import WINDOWS, window_bounds  # noqa: E402
from simulation.orchestrator.schedule import WINDOW_SHARE  # noqa: E402

DAY = 86_400_000
start0 = window_bounds(WINDOWS[0][0])[0]
fig, ax = figure(150, 34)
fills = {"train": "#C9D4CE", "validation": "#E3E9E6", "test": "#F1F4F2"}
for name, start_text, _end_text in WINDOWS:
    start, end = window_bounds(name)
    left, width = (start - start0) / DAY, (end - start) / DAY
    ax.barh(0, width, left=left, height=0.62, color=fills[name], edgecolor=SUBTLE, linewidth=0.6)
    share = round(WINDOW_SHARE[name] * 100)
    ax.text(left + width / 2, 0.07, name, ha="center", va="center", color=INK, fontsize=8.5)
    ax.text(
        left + width / 2,
        -0.17,
        f"{width:.0f} days · {share}%",
        ha="center",
        va="center",
        color=MUTED,
        fontsize=6.8,
    )
    ax.text(left, -0.52, start_text[:10], ha="center", va="top", color=MUTED, fontsize=7)
ax.text(
    (window_bounds(WINDOWS[-1][0])[1] - start0) / DAY,
    -0.52,
    WINDOWS[-1][2][:10],
    ha="center",
    va="top",
    color=MUTED,
    fontsize=7,
)
ax.set_xlim(-2, 63)
ax.set_ylim(-0.75, 0.45)
ax.axis("off")
ax.grid(False)
ax.axhline(-0.36, color=LINE, linewidth=0.6)
save(fig, args.out)
