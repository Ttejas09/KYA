"""Primer: plain against grouped folds, as a picture. Toy example (not our code): 10 made-up
people with 4 visits each, dealt into 5 folds by scikit-learn's own KFold (shuffled, seed 0)
and GroupKFold. Each panel shows which visits fold 1 holds out. The books' own chart.
"""

import numpy as np
from chart_style import INK, JADE, LINE, MUTED, chart_args, figure, save
from matplotlib.patches import Rectangle
from sklearn.model_selection import GroupKFold, KFold

args = chart_args()
people, visits = 10, 4
person = np.repeat(np.arange(people), visits)
x = np.zeros((people * visits, 1))
plain = set(next(KFold(5, shuffle=True, random_state=0).split(x))[1].tolist())
grouped = set(next(GroupKFold(5).split(x, groups=person))[1].tolist())

fig, ax = figure(150, 60)
ax.grid(visible=False)
for panel, (title, held) in enumerate((("plain folds", plain), ("grouped folds", grouped))):
    left = panel * (visits + 4)
    for row in range(people):
        out = [row * visits + col in held for col in range(visits)]
        for col in range(visits):
            colour = JADE if out[col] else LINE
            ax.add_patch(Rectangle((left + col, people - 1 - row), 0.86, 0.8, color=colour))
        if 0 < sum(out) < visits:
            ax.text(
                left + visits + 0.1, people - 0.65 - row, "both sides", fontsize=6.5, color=MUTED
            )
    ax.text(left, people + 0.3, title, fontsize=8, color=INK, weight="bold")
ax.set_yticks([people - 0.6 - r for r in range(people)])
ax.set_yticklabels([f"person {r + 1}" for r in range(people)], fontsize=7)
ax.set_xticks([])
ax.set_xlim(-0.2, 2 * visits + 6)
ax.set_ylim(-1.2, people + 1)
for side in ("left", "bottom"):
    ax.spines[side].set_visible(False)
ax.tick_params(left=False)
ax.text(0, -0.9, "one square = one visit; jade = held out by fold 1, grey = trained on", fontsize=7)
save(fig, args.out)
