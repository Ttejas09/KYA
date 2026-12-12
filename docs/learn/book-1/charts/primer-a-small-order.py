"""Book 1, primers: how often one trivial signature passes for each of the five weak public keys.

Reads the numbers from the capture docs/learn/_captures/1-primer-a-small-order.txt, recorded at
the pin by docs/learn/_tools/capture_scripts/1_primer_a_small_order.py: for each key, how many of
64 messages the cryptography library alone accepted, and how many our verify() accepted. The
books' own chart.
"""

import re

from chart_style import INK, JADE, LINE, MUTED, REPO, chart_args, figure, save

args = chart_args()
capture = (REPO / "docs/learn/_captures/1-primer-a-small-order.txt").read_text(encoding="utf-8")
rows = re.findall(r"^(y = [^ ]+(?: - [^ ]+)?)\s+\S+\s+(\d+) of 64\s+(\d+) of 64$", capture, re.M)
assert len(rows) == 5, rows

fig, ax = figure(150, 52)
for i, (_name, library, ours) in enumerate(rows):
    library, ours = int(library), int(ours)
    ax.barh(i - 0.17, library, height=0.3, color=MUTED, linewidth=0)
    ax.text(
        library + 0.8,
        i - 0.17,
        f"library alone: {library} of 64",
        va="center",
        fontsize=7,
        color=INK,
    )
    ax.barh(i + 0.17, max(ours, 0.25), height=0.3, color=JADE, linewidth=0)
    ax.text(
        ours + 0.8, i + 0.17, f"our verify(): {ours} of 64", va="center", fontsize=7, color=JADE
    )
ax.set_yticks(range(len(rows)))
ax.set_yticklabels([name for name, _, _ in rows], fontsize=7.5)
ax.set_ylim(len(rows) - 0.5, -0.6)
ax.set_xlim(0, 84)
ax.set_xticks([0, 16, 32, 48, 64])
ax.set_xlabel("messages, of 64, on which the trivial signature was accepted", fontsize=7.5)
ax.axvline(64, color=LINE, linewidth=0.6)
ax.grid(axis="y", visible=False)
save(fig, args.out)
