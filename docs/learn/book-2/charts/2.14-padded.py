"""Chapter 2.14: golden G04 padded with telemetry, in the three recorded runs of the harness.

The `padded` rows of results/latency/latency.json at three commits: the first run (6255b2b,
before actor model A), the rerun after 2.8 (0564db3) and the rerun after 2.11 at the pin.
Measured by `python kya.py latency` on the lead's laptop, not by this book. The books' own chart.
"""

from chart_style import INK, JADE, MUTED, SUBTLE, chart_args, figure, git_json, save

args = chart_args()
runs = [
    ("6255b2b", "first run, before model A", SUBTLE, (0, (2, 2))),
    ("0564db3", "after 2.8 (model A)", MUTED, (0, (5, 2))),
    (args.pin, "at the pin, after 2.11", JADE, "-"),
]
fig, ax = figure(150, 64)
for commit, words, colour, style in runs:
    rows = git_json(commit, "results/latency/latency.json")["padded"]
    xs = range(len(rows))
    ax.plot(xs, [r["p50"] for r in rows], color=colour, linestyle=style, marker="o", markersize=3)
    ax.text(
        len(rows) - 1 + 0.08,
        rows[-1]["p50"],
        f"{commit[:7]}  {words}",
        va="center",
        fontsize=6.8,
        color=INK,
    )
    if commit == args.pin:
        labels = [f"{r['visit'].split(' to ')[1]}\n{r['events_sent']:,} sent" for r in rows]
ax.axhline(30, color=INK, linewidth=0.7, linestyle=(0, (1, 2)))
ax.text(0, 30.8, "30 ms: the design's p95 target for a whole decision", fontsize=6.8, color=MUTED)
ax.set_xticks(range(len(labels)))
ax.set_xticklabels(labels, fontsize=7)
ax.set_xlim(-0.3, len(labels) + 1.4)
ax.set_ylim(0, 40)
ax.set_ylabel("Milliseconds (p50 of 12 timings)")
save(fig, args.out)
