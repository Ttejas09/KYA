"""Book 2, chapter 2.4: recorded agent sessions by page-reading mode and split.

Read at the pin from data/DATASET_CARD.md, the table "Who drove the sessions" (its three agent
rows, "train / validation / test"). Counts only, as the card states them; nothing is computed
on any session here.
"""

import re

from chart_style import INK, JADE, MUTED, SUBTLE, chart_args, figure, git_text, save

args = chart_args()
card = git_text(args.pin, "data/DATASET_CARD.md")
ROWS = [
    ("Page-code agent", "Page code\n(browser-use)"),
    ("Accessibility-tree agent", "Accessibility tree\n(Playwright MCP + our loop)"),
    ("Screenshot agent", "Screenshots\n(Midscene, held out)"),
]
counts = []
for start, _label in ROWS:
    line = next(row for row in card.splitlines() if row.startswith(f"| {start} |"))
    counts.append([int(n) for n in re.search(r"(\d+) / (\d+) / (\d+)", line).groups()])

SPLITS = ["train", "validation", "test"]
SHADES = [JADE, SUBTLE, "#B9C4BE"]  # neutral: a split is not a lane or an action
fig, ax = figure(150, 46)
y = list(range(len(ROWS)))[::-1]
left = [0] * len(ROWS)
for s in range(len(SPLITS)):
    widths = [row[s] for row in counts]
    ax.barh(y, widths, left=left, height=0.56, color=SHADES[s], edgecolor="white", linewidth=0.8)
    for yi, x0, w in zip(y, left, widths, strict=True):
        if w:
            colour = "white" if s < 2 else INK
            ax.text(x0 + w / 2, yi, str(w), ha="center", va="center", fontsize=7.5, color=colour)
    left = [a + b for a, b in zip(left, widths, strict=True)]
for yi, total in zip(y, left, strict=True):
    ax.text(total + 1.5, yi, f"{total} sessions", va="center", fontsize=7.5, color=MUTED)
ax.set_yticks(y, [label for _start, label in ROWS], fontsize=7.5)
ax.set_xlim(0, 100)
ax.set_xlabel("recorded agent sessions kept in dataset v1")
ax.grid(axis="y", visible=False)
for s, split in enumerate(SPLITS):  # a direct key above the bars, no legend box
    ax.text(2 + s * 22, len(ROWS) - 0.35, "■", color=SHADES[s], fontsize=9, va="center")
    ax.text(5 + s * 22, len(ROWS) - 0.35, split, color=INK, fontsize=7.5, va="center")
ax.set_ylim(-0.5, len(ROWS) - 0.1)
save(fig, args.out)
