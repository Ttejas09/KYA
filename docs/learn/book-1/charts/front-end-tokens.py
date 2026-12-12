"""Book 1, chapter "The front end and its freeze": the 30 colour tokens of the frozen bank.

Read from bank/app/static/styles.css at the pin: every `--name: #hex;` line inside `:root`. The
swatches are drawn in the tokens' own colours (the colours are the data); every label is in ink.
"""

import re

from chart_style import INK, MUTED, SUBTLE, chart_args, figure, git_text, save
from matplotlib.patches import Rectangle

args = chart_args()
css = git_text(args.pin, "bank/app/static/styles.css")
root = css[css.index(":root {") : css.index("}", css.index(":root {"))]
tokens = re.findall(r"--([a-z0-9-]+):\s*(#[0-9A-Fa-f]{6})\s*;", root)
assert len(tokens) == 30, len(tokens)


def family(name: str) -> str:
    head = name.split("-")[0]
    return head if head in ("jade", "brass", "success", "danger", "warning", "info") else "neutral"


groups: dict[str, list[tuple[str, str]]] = {}
for name, hex_value in tokens:
    groups.setdefault(family(name), []).append((name, hex_value))
TITLES = {
    "jade": "jade: the brand",
    "brass": "brass: the accent",
    "neutral": "ink, lines and ground",
    "success": "success",
    "danger": "danger",
    "warning": "warning",
    "info": "info",
}
ROWS = [["jade", "brass"], ["neutral"], ["success", "danger"], ["warning", "info"]]
assert sorted(g for row in ROWS for g in row) == sorted(groups)

CELL, SW_W, SW_H, ROW_H = 16.0, 14.0, 7.0, 19.0  # millimetres
fig, ax = figure(160, 4 * ROW_H)
ax.set_axis_off()
ax.set_xlim(0, 160)
ax.set_ylim(0, 4 * ROW_H)
ax.set_aspect("equal")
for r, row in enumerate(ROWS):
    top = 4 * ROW_H - r * ROW_H
    col = 0
    for g in row:
        ax.text(col * CELL, top - 1.2, TITLES[g], fontsize=7, color=MUTED, va="top")
        for name, hex_value in groups[g]:
            x, y = col * CELL, top - 4.5 - SW_H
            ax.add_patch(
                Rectangle((x, y), SW_W, SW_H, facecolor=hex_value, edgecolor=SUBTLE, linewidth=0.4)
            )
            short = name if g == "neutral" else name.split("-", 1)[1]
            ax.text(x, y - 0.8, short, fontsize=7, color=INK, va="top")
            ax.text(x, y - 3.9, hex_value.upper(), fontsize=7, color=MUTED, va="top")
            col += 1
        col += 0.5 if g != row[-1] else 0
save(fig, args.out)
