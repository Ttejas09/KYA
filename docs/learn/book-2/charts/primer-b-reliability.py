"""Primer: a reliability picture. Toy example (not our code): 2,000 made-up yes/no cases, an
overconfident model (its log-odds twice too large), then the same model divided by the
temperature that fits best. Each dot is a tenth of the cases, by stated probability. The books'
own chart.
"""

import numpy as np
from chart_style import INK, JADE, MUTED, SUBTLE, chart_args, figure, save

args = chart_args()
rng = np.random.default_rng(42)
truth_logit = rng.normal(0, 1.2, 2_000)
happened = rng.random(2_000) < 1 / (1 + np.exp(-truth_logit))
said_logit = 2.0 * truth_logit  # overconfident: it says 0.99 where 0.9 is true


def log_loss(t):
    p = np.clip(1 / (1 + np.exp(-said_logit / t)), 1e-9, 1 - 1e-9)
    return -np.mean(np.where(happened, np.log(p), np.log(1 - p)))


best_t = min(np.arange(0.5, 4.01, 0.05), key=log_loss)


def dots(t):
    p = 1 / (1 + np.exp(-said_logit / t))
    order = np.argsort(p)
    tenths = np.array_split(order, 10)
    return [p[i].mean() for i in tenths], [happened[i].mean() for i in tenths]


fig, ax = figure(110, 74)
ax.plot([0, 1], [0, 1], color=SUBTLE, linewidth=0.8, linestyle="--")
ax.text(0.62, 0.55, "perfectly calibrated", fontsize=7, color=MUTED, rotation=33)
for t, colour, name in ((1.0, MUTED, "as trained (T = 1)"), (best_t, JADE, f"T = {best_t:.2f}")):
    xs, ys = dots(t)
    ax.plot(xs, ys, marker="o", markersize=3.5, color=colour, linewidth=1.2)
    ax.text(xs[1] + 0.03, ys[1] - 0.03, name, fontsize=7.5, color=INK)
ax.set_xlim(0, 1)
ax.set_ylim(0, 1)
ax.set_xlabel("what the model said (mean probability in each tenth)")
ax.set_ylabel("how often it happened")
save(fig, args.out)
