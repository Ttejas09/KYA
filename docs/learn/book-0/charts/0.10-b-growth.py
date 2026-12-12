"""Chapter 0.10: how many assumptions we had added (B rows) after each commit that changed the page.

For every commit up to the pin that touched docs/decisions/assumptions.md (git log, oldest
first), the page is read at that commit and its "| B<n> |" table rows are counted. Each row is
labelled with the step its commit names in its subject; "step 1.8 docs" is the lead's commit
titled "New", which CONTEXT §8 lists as the step 1.8 docs. The books' own chart.
"""

import re
import subprocess

from chart_style import INK, JADE, LINE, MUTED, REPO, chart_args, figure, save

args = chart_args()
PAGE = "docs/decisions/assumptions.md"
history = subprocess.run(
    ["git", "-C", str(REPO), "log", "--reverse", "--format=%h|%s", args.pin, "--", PAGE],
    capture_output=True,
    text=True,
    check=True,
).stdout.splitlines()


def step_of(subject: str) -> str:
    found = re.match(r"(Step|Contract) ([\d.]+)", subject)
    if found:
        return (
            f"step {found.group(2)}" if found.group(1) == "Step" else f"contract {found.group(2)}"
        )
    return "step 1.8 docs" if subject == "New" else "a fix"


points = []
for line in history:
    commit, subject = line.split("|", 1)
    text = subprocess.run(
        ["git", "-C", str(REPO), "show", f"{commit}:{PAGE}"],
        capture_output=True,
        check=True,
    ).stdout.decode("utf-8")
    rows = re.findall(r"^\| B\d+ \|", text, flags=re.M)
    points.append((f"{commit}  {step_of(subject)}", len(rows)))

fig, ax = figure(150, 74)
ys = list(range(len(points)))[::-1]
counts = [n for _, n in points]
previous = None
for y, n in zip(ys, counts, strict=True):
    grew = previous is None or n != previous
    ax.barh(y, n, height=0.62, color=JADE if grew else LINE)
    ax.text(n + 0.4, y, str(n), va="center", fontsize=7.5, color=INK if grew else MUTED)
    previous = n
ax.set_yticks(ys)
ax.set_yticklabels([label for label, _ in points], fontsize=7.5, color=INK, family="monospace")
ax.set_xlim(0, max(counts) + 3)
ax.set_xlabel("B rows on the page after the commit (jade: the count grew)")
ax.grid(axis="y", visible=False)
save(fig, args.out)
