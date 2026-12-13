"""Chapter 2.14: each row of the design's p.21 table, its measured p50 and p95, and its bound.

Times from results/latency/latency.json at the pin (`steps`); each row's bound in ms from STEPS
in evaluation/latency/__init__.py at the pin (the harness's reading of the design's words).
Measured by `python kya.py latency` on the lead's laptop, not by this book. The books' own chart.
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
from evaluation.latency import STEPS  # noqa: E402  (the pinned code, checked above)

data = git_json(args.pin, "results/latency/latency.json")
bounds = {name: bound for name, bound, _, _ in STEPS}
rows = data["steps"]
fig, ax = figure(160, 74)
for y, row in enumerate(rows):
    bound = bounds[row["step"]]
    ax.text(-0.15, y, row["step"], ha="right", va="center", fontsize=7.2, color=INK)
    ax.plot([bound, bound], [y - 0.32, y + 0.32], color=INK, linewidth=1.2)
    ax.text(bound + 0.06, y - 0.36, f"bound {bound:g} ms", fontsize=6.4, color=MUTED, va="bottom")
    if "p95_ms" not in row:
        ax.text(0.05, y, "not built: no measurement", va="center", fontsize=7, color=MUTED)
        continue
    ax.plot([row["p50_ms"], row["p95_ms"]], [y, y], color=SUBTLE, linewidth=1)
    ax.plot([row["p50_ms"]], [y], "o", markersize=4, markerfacecolor="white", color=JADE)
    ax.plot([row["p95_ms"]], [y], "o", markersize=4.5, color=JADE)
    label = f"p95 {row['p95_ms']:g}"
    if not row["within"]:
        label += "  over its bound"
    if "note" in row:
        label += "  (model A only)"
    ax.text(row["p95_ms"] + 0.1, y + 0.1, label, va="bottom", fontsize=6.6, color=INK)
ax.set_ylim(len(rows) - 0.4, -0.7)
ax.set_xlim(0, 5.6)
ax.set_yticks([])
ax.set_xlabel("Milliseconds per decision (hollow dot p50, filled dot p95)")
ax.spines["left"].set_visible(False)
ax.grid(axis="y", visible=False)
save(fig, args.out)
