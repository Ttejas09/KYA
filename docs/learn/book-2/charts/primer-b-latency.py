"""Primer: why p95 and not the mean. Toy example (not our code): the same 100 made-up timings as
the capture 2-primer-b-latency (seed 5), on a log scale, with the mean, p50 and p95 drawn by
the harness's method (statistics.quantiles, n=100, inclusive). The books' own chart.
"""

import random
import statistics

from chart_style import ACTIONS, INK, JADE, MUTED, chart_args, figure, save

args = chart_args()
rng = random.Random(5)
timings = [rng.lognormvariate(0.5, 0.3) for _ in range(95)]
timings += [rng.uniform(6, 9) for _ in range(4)] + [97.0]
cuts = statistics.quantiles(timings, n=100, method="inclusive")
lines = (
    ("p50", statistics.median(timings), JADE),
    ("mean", statistics.fmean(timings), ACTIONS["hold"]),
    ("p95", cuts[94], INK),
)

fig, ax = figure(150, 42)
jitter = random.Random(1)
ax.scatter(timings, [jitter.uniform(-0.3, 0.3) for _ in timings], s=7, color=MUTED, linewidths=0)
for n, (name, value, colour) in enumerate(lines):
    ax.axvline(value, color=colour, linewidth=1.1)
    ax.text(value * 1.04, 0.42 - 0.2 * n, f"{name} {value:.2f} ms", fontsize=7.5, color=INK)
ax.axvline(30, color=MUTED, linewidth=0.8, linestyle="--")
ax.text(31.5, -0.45, "30 ms target", fontsize=7, color=MUTED)
ax.set_xscale("log")
ax.set_xlim(0.8, 130)
ax.set_ylim(-0.55, 0.6)
ax.set_yticks([])
ax.spines["left"].set_visible(False)
ax.set_xlabel("time for one decision (ms, log scale); one dot = one decision")
save(fig, args.out)
