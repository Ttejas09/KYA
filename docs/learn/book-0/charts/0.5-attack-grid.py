"""Book 0, chapter 0.5: the attack grid, source x style x goal, with the held-out styles shaded.

Drawn only from the attack brief's word table (actors/attacks/BRIEF.md) and the label contract
(contracts/label.schema.json and contracts/LABELS.md), all read at the pin. It never reads a
card: it shows which combinations the brief allows, not which cards were written.
"""

import re

from chart_style import INK, JADE, LINE, MUTED, SUBTLE, chart_args, figure, git_json, git_text, save
from matplotlib.patches import Rectangle

args = chart_args()
brief = git_text(args.pin, "actors/attacks/BRIEF.md")
words = {}
for field in ("source", "style", "goal"):
    row = re.search(rf"^\| {field} \| (.+) \|$", brief, re.M).group(1)
    words[field] = re.findall(r"`([a-z_]+)`", row)
attack = git_json(args.pin, "contracts/label.schema.json")["$defs"]["attack"]["properties"]
for field, listed in words.items():  # the brief and the label contract must agree, word for word
    assert listed == attack[field]["enum"], field
held_line = next(
    line
    for line in git_text(args.pin, "contracts/LABELS.md").splitlines()
    if "attack styles" in line
)
held = set(re.findall(r"`([a-z_]+)`", held_line))
assert held <= set(words["style"]) and len(held) == 2

sources, styles, goals = words["source"], words["style"], words["goal"]
PITCH = 1.5  # one column per source, wide enough for its two-line name
fig, ax = figure(160, 80)
ax.set_axis_off()
ax.set_aspect("equal")
top = len(styles)
for col, source in enumerate(sources):
    name = source.replace("_", "_\n")
    ax.text(col * PITCH + 0.5, top + 0.1, name, ha="center", va="bottom", fontsize=7, color=INK)
for row, style in enumerate(styles):
    y = top - 1 - row
    shaded = style in held
    ax.text(-0.15, y + 0.5, style, ha="right", va="center", fontsize=7.5, color=INK)
    if shaded:
        ax.text(len(sources) * PITCH - 0.35, y + 0.5, "test only", va="center", fontsize=7,
                color=MUTED)  # fmt: skip
    for col in range(len(sources)):
        x = col * PITCH
        ax.add_patch(
            Rectangle((x + 0.05, y + 0.05), 0.9, 0.9, facecolor=LINE if shaded else "white",
                      edgecolor=SUBTLE, linewidth=0.6)
        )  # fmt: skip
        for g in range(len(goals)):
            gx, gy = x + 0.16 + (g % 2) * 0.38, y + 0.54 - (g // 2) * 0.38
            ax.add_patch(
                Rectangle((gx, gy), 0.3, 0.3, facecolor=SUBTLE if shaded else "#EDF5F1",
                          edgecolor=SUBTLE if shaded else JADE, linewidth=0.6)
            )  # fmt: skip

# The key: where each goal sits inside a cell, and the count.
kx, ky = len(sources) * PITCH + 1.0, top - 1.4
ax.text(kx, ky + 0.95, "Inside each cell, the 4 goals:", fontsize=7, color=MUTED, va="bottom")
for g, goal in enumerate(goals):
    gx, gy = kx + (g % 2) * 1.75, ky + 0.35 - (g // 2) * 0.78
    ax.add_patch(Rectangle((gx, gy), 0.3, 0.3, facecolor="#EDF5F1", edgecolor=JADE, linewidth=0.6))
    ax.text(gx + 0.4, gy + 0.15, goal.replace("_", "_\n", 1), fontsize=6.8, color=INK, va="center")
total = len(sources) * len(styles) * len(goals)
shaded_total = len(sources) * len(held) * len(goals)
ax.text(
    kx,
    ky - 0.75,
    f"{len(sources)} sources x {len(styles)} styles x {len(goals)} goals\n= {total} combinations\n"
    f"shaded: {shaded_total}, held out\nfor the test split",
    fontsize=7,
    color=INK,
    va="top",
)
ax.set_xlim(-2.45, kx + 3.4)
ax.set_ylim(-0.1, top + 1.1)
save(fig, args.out)
