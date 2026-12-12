"""Chapter 2.15: from the recorded sessions to the labelled dataset, per split.

Every count is read from data/splits/SPLITS.json at the pin: recorded = all sessions in
`membership` less the generated ones in `files`; dropped = `excluded`; kept per split = `counts`;
copies = `generated`. The books' own chart.
"""

from chart_style import INK, JADE, LINE, MUTED, SUBTLE, chart_args, figure, git_json, save

args = chart_args()
s = git_json(args.pin, "data/splits/SPLITS.json")
copies = sum(1 for f in s["files"].values() if f.get("generated"))
recorded = len(s["membership"]) - copies
kept = {split: sum(c.values()) for split, c in s["counts"].items()}
dropped = s["excluded"]
colour = {"train": JADE, "validation": SUBTLE, "test": INK}

fig, ax = figure(160, 58)
rows = ["Recorded", "Dropped", "Kept", "Labelled"]


def bar(y, left, width, fill, text, hatch=None, light=False):
    ax.barh(y, width, left=left, height=0.56, color=fill, hatch=hatch, edgecolor="white", lw=0.6)
    ax.text(
        left + width / 2,
        y,
        text,
        ha="center",
        va="center",
        fontsize=6.8,
        color=INK if light else "white",
    )


bar(0, 0, recorded, MUTED, f"{recorded:,} sessions")
left = 0
for reason, n in dropped.items():
    bar(1, left, n, LINE, "", light=True)
    left += n
ax.text(
    left + 8,
    1,
    " + ".join(f"{n} {r}" for r, n in dropped.items()),
    va="center",
    fontsize=6.8,
    color=INK,
)
for y, with_copies in ((2, False), (3, True)):
    left = 0
    for split in ("train", "validation", "test"):
        bar(y, left, kept[split], colour[split], f"{split} {kept[split]}")
        left += kept[split]
        if split == "train" and with_copies:
            bar(y, left, copies, JADE, f"{copies} copies, train only", hatch="////")
            left += copies
    ax.text(left + 8, y, f"{left:,}", va="center", fontsize=7.2, color=INK)
ax.set_yticks(range(len(rows)))
ax.set_yticklabels(rows, fontsize=7.5)
ax.set_ylim(3.6, -0.6)
ax.set_xlim(0, max(recorded, left) * 1.12)
ax.set_xlabel("Sessions")
ax.grid(axis="y", visible=False)
save(fig, args.out)
