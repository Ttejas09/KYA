"""Chapter 2.14: total time per decision against the visit's length in events.

Recorded visits grouped by their number of events (`by_length`), from
results/latency/latency.json at the pin. Measured by `python kya.py latency` on the lead's
laptop (556 visits, 50 timings each), not by this book. The books' own chart.
"""

from chart_style import INK, JADE, MUTED, SUBTLE, chart_args, figure, git_json, save

args = chart_args()
data = git_json(args.pin, "results/latency/latency.json")
bins = data["by_length"]
xs = range(len(bins))
fig, ax = figure(150, 60)
ax.plot(xs, [b["p50"] for b in bins], color=SUBTLE, marker="o", markersize=3.5, label="p50")
ax.plot(xs, [b["p95"] for b in bins], color=JADE, marker="o", markersize=3.5, label="p95")
for x, b in zip(xs, bins, strict=True):
    ax.text(x, b["p95"] + 0.35, f"{b['p95']:g}", ha="center", fontsize=6.8, color=INK)
    ax.text(x, b["p50"] - 0.75, f"{b['p50']:g}", ha="center", fontsize=6.8, color=MUTED)
ax.text(len(bins) - 1 + 0.12, bins[-1]["p95"], "p95", va="center", fontsize=7, color=INK)
ax.text(len(bins) - 1 + 0.12, bins[-1]["p50"], "p50", va="center", fontsize=7, color=MUTED)
ax.set_xticks(list(xs))
ax.set_xticklabels([f"{b['events']} events\n{b['decisions']:,} timed" for b in bins], fontsize=7)
ax.set_xlim(-0.4, len(bins) - 0.4)
ax.set_ylim(0, 9)
ax.set_ylabel("Milliseconds, body in to answer ready")
save(fig, args.out)
