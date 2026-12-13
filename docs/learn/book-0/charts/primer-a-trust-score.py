"""Primer chart: the trust score our own function gives for each probability of fraud.

Computed by trust_score() in common/decision_math.py at the pin (not measured data). The marked
points are the ones the primer's capture prints; 0.93 is the design's p.12 sample.
"""

from chart_style import INK, JADE, MUTED, SUBTLE, chart_args, figure, require_pinned_tree, save

args = chart_args()
require_pinned_tree(args.pin)
from common.decision_math import trust_score  # noqa: E402  (the pinned code, checked above)

ps = [i / 1000 for i in range(1, 1000)]
fig, ax = figure(150, 62)
ax.plot(ps, [trust_score(p) for p in ps], color=JADE, linewidth=1.2)
offsets = {0.01: (6, 2), 0.07: (6, 2), 0.2: (6, 3), 0.5: (6, 4), 0.93: (-4, 8)}
for p, offset in offsets.items():
    score = trust_score(p)
    ax.plot([p], [score], marker="o", markersize=4.5, color=JADE, markeredgecolor="white")
    align = "right" if offset[0] < 0 else "left"
    ax.annotate(
        f"p = {p}  →  {score}",
        (p, score),
        xytext=offset,
        textcoords="offset points",
        color=INK,
        fontsize=7.5,
        ha=align,
    )
ax.set_xlim(0, 1)
ax.set_ylim(0, 100)
ax.set_xlabel("Probability of fraud, p")
ax.set_ylabel("Trust score")
ax.axhline(50, color=SUBTLE, linewidth=0.6, linestyle=(0, (2, 2)))
ax.text(0.995, 52, "50 = even odds", ha="right", color=MUTED, fontsize=7)
save(fig, args.out)
