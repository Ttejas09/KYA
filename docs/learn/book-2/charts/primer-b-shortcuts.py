"""Primer: the shortcut check's strongest single facts, from data/splits/SHORTCUTS.json at the pin
(checks[*].strongest, .flagged; flag_auc). Real sessions in train and validation only. A fact is
flagged at AUC 0.90 or more (or 0.10 or less), or when it is pure (shortcuts.py). The books' own
chart.
"""

from chart_style import ACTIONS, INK, JADE, LINE, MUTED, chart_args, figure, git_json, save

args = chart_args()
report = git_json(args.pin, "data/splits/SHORTCUTS.json")
names = {
    "agent fraud vs legitimate agents": "agent fraud\nvs legitimate agents",
    "card runs vs other agent runs": "card runs\nvs other agent runs",
}
checks = [c for c in report["checks"] if c["comparison"] in names]

fig, ax = figure(150, 56)
ax.grid(axis="y", visible=False)
for edge in (1 - report["flag_auc"], report["flag_auc"]):
    ax.axvspan(*((0, edge) if edge < 0.5 else (edge, 1)), color=ACTIONS["hold"], alpha=0.08)
    ax.axvline(edge, color=ACTIONS["hold"], linewidth=0.8)
ax.axvline(0.5, color=LINE, linewidth=0.8)
ax.text(0.505, 1.55, "0.5: no better than a coin", fontsize=6.5, color=MUTED)
ax.text(report["flag_auc"] + 0.005, 1.55, "flagged by AUC", fontsize=6.5, color=INK)
for y, check in enumerate(checks):
    for fact, auc in check["strongest"].items():
        flagged = fact in check["flagged"]
        ax.scatter(
            auc, y, s=22, color=JADE if flagged else "white", edgecolors=JADE if flagged else MUTED
        )
    top = max(check["strongest"].items(), key=lambda kv: abs(kv[1] - 0.5))
    ax.text(top[1], y + 0.22, f"{top[0]} {top[1]}", fontsize=6.5, color=INK, ha="center")
ax.set_yticks(range(len(checks)))
ax.set_yticklabels([names[c["comparison"]] for c in checks], fontsize=7.5, color=INK)
ax.set_ylim(-0.6, 1.8)
ax.set_xlim(0, 1)
ax.set_xlabel("AUC of one fact alone (filled: flagged, here by purity)")
save(fig, args.out)
