"""Chapter 2.15: the three time windows runs are split by, and where the volunteers' visits fell.

The windows are WINDOWS in simulation/orchestrator/plan.py at the pin; the kept run sessions per
window are the bot and agent counts in data/splits/SPLITS.json (`counts`); the volunteers' day is
the one docs/decisions/dataset-v1.md names at the pin. The books' own chart.
"""

import datetime as dt
import re

from chart_style import INK, JADE, MUTED, SUBTLE, chart_args, figure, git_json, git_text, save

args = chart_args()
plan = git_text(args.pin, "simulation/orchestrator/plan.py")
windows = re.findall(r'\("(\w+)", "([\d-]+) 00:00", "([\d-]+) 00:00"\)', plan)
counts = git_json(args.pin, "data/splits/SPLITS.json")["counts"]
record = git_text(args.pin, "docs/decisions/dataset-v1.md")
day = re.search(r"morning of (\d+) Dec", record).group(1)
volunteers = sum(c.get("human legitimate", 0) for c in counts.values())


def when(text):
    return dt.date.fromisoformat(text)


start = when(windows[0][1])
colour = {"train": JADE, "validation": SUBTLE, "test": INK}
fig, ax = figure(160, 42)
for name, a, b in windows:
    x0, x1 = (when(a) - start).days, (when(b) - start).days
    runs = sum(n for key, n in counts[name].items() if not key.startswith("human"))
    ax.barh(0, x1 - x0, left=x0, height=0.5, color=colour[name], edgecolor="white", lw=1)
    ax.text(
        (x0 + x1) / 2,
        0,
        f"{name}\n{x1 - x0} days",
        ha="center",
        va="center",
        fontsize=7,
        color="white",
    )
    ax.text((x0 + x1) / 2, -0.42, f"{runs} run sessions kept", ha="center", fontsize=6.8, color=INK)
    ax.text(x0, 0.42, f"{when(a).day} {when(a):%b}", ha="center", fontsize=6.6, color=MUTED)
end = when(windows[-1][2])
ax.text((end - start).days, 0.42, f"{end.day} {end:%b %Y}", ha="center", fontsize=6.6, color=MUTED)
x = (dt.date(start.year, 12, int(day)) - start).days
ax.annotate(
    f"all {volunteers} volunteer visits: the morning of {day} Dec,\n"
    "inside validation, so volunteers are split by person instead",
    xy=(x, 0.25),
    xytext=(x - 30, 0.95),
    fontsize=6.8,
    color=INK,
    arrowprops={"arrowstyle": "-", "color": SUBTLE, "lw": 0.7},
)
ax.set_xlim(-2, (end - start).days + 3)
ax.set_ylim(-0.7, 1.35)
ax.axis("off")
save(fig, args.out)
