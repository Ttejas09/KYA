"""Chapter 0.9: which lanes each golden expects to speak, from its must_cite codes.

For every golden, its expected.json lists the codes the scorer must cite (must_cite); the
catalogue (contracts/reason_codes.toml) gives each code's lane. A dot counts that golden's
must_cite codes from that lane. Both files are read at the pinned commit. The books' own chart.
"""

import json
import subprocess
import tomllib

from chart_style import INK, LANES, LINE, MUTED, REPO, chart_args, figure, git_text, save

args = chart_args()
catalogue = tomllib.loads(git_text(args.pin, "contracts/reason_codes.toml"))
codes = catalogue["codes"]
folders = sorted(
    {
        path.split("/")[2]
        for path in subprocess.run(
            ["git", "-C", str(REPO), "ls-tree", "-r", "--name-only", args.pin, "contracts/golden"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.split()
        if path.count("/") == 3
    }
)
lanes = list(LANES)
fig, ax = figure(150, 86)
for row, folder in enumerate(folders):
    expected = json.loads(git_text(args.pin, f"contracts/golden/{folder}/expected.json"))
    for col, lane in enumerate(lanes):
        n = sum(codes[c]["lane"] == lane for c in expected["must_cite"])
        if n:
            ax.scatter([col], [row], s=70 + 45 * n, color=LANES[lane], zorder=3, linewidths=0)
            ax.text(col, row, str(n), ha="center", va="center", fontsize=7, color="white", zorder=4)
        else:
            ax.scatter([col], [row], s=6, color=LINE, zorder=2, linewidths=0)
    words = folder[4:].replace("_", " ")
    ax.text(-0.55, row, f"{folder[:3]}  {words}", ha="right", va="center", fontsize=7, color=INK)
ax.set_xticks(range(len(lanes)))
ax.set_xticklabels(lanes, fontsize=7.5)
ax.xaxis.tick_top()
ax.tick_params(axis="x", length=0, colors=MUTED)
ax.set_yticks([])
ax.set_xlim(-0.5, len(lanes) - 0.5)
ax.set_ylim(len(folders) - 0.5, -0.6)
for side in ("left", "bottom", "top", "right"):
    ax.spines[side].set_visible(False)
ax.grid(False)
save(fig, args.out)
