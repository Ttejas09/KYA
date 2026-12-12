"""Book 1, chapter 1.12: the agent fleet A0101-A0124 on the timeline.

Registrations and revocations are ROSTER in simulation/registry/roster.py at the pin (fleet()
and FLEET_REVOKED); the history and runs windows are HISTORY_START, HISTORY_END and RUNS_END
in simulation/principals/world.py. Nothing is measured.
"""

from datetime import datetime

from chart_style import INK, JADE, LINE, MUTED, chart_args, figure, require_pinned_tree, save

args = chart_args()
require_pinned_tree(args.pin)
from simulation.principals.world import HISTORY_END, HISTORY_START, RUNS_END  # noqa: E402
from simulation.registry.roster import IST, ROSTER, TIME_FORMAT  # noqa: E402

fleet = [e for e in ROSTER if e.model is not None]
operators = sorted({e.operator_id for e in fleet})


def when(text: str) -> datetime:
    return datetime.strptime(text, TIME_FORMAT)


def from_ms(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, IST).replace(tzinfo=None)


fig, ax = figure(160, 50)
ax.grid(axis="y", visible=False)
ax.axvspan(from_ms(HISTORY_START), from_ms(HISTORY_END), color=LINE, alpha=0.55, linewidth=0)
ax.axvspan(from_ms(HISTORY_END), from_ms(RUNS_END), color=LINE, alpha=1.0, linewidth=0)
ax.text(from_ms(HISTORY_START), 3.05, " history (1 May to 31 Oct)", fontsize=7, color=MUTED)
ax.text(from_ms(HISTORY_END), 3.05, " runs (1 Nov to 31 Dec)", fontsize=7, color=MUTED)
for row, operator in enumerate(operators):
    mine = [e for e in fleet if e.operator_id == operator]
    dates = [when(e.registered) for e in mine]
    ax.plot(dates, [row] * len(dates), linestyle="none", marker="o", markersize=4.5, color=JADE,
            markeredgecolor="white", markeredgewidth=0.6)  # fmt: skip
    ax.annotate(mine[0].agent_id, (dates[0], row), xytext=(0, -10), textcoords="offset points",
                ha="center", fontsize=7, color=INK)  # fmt: skip
    ax.annotate(mine[-1].agent_id, (dates[-1], row), xytext=(0, -10), textcoords="offset points",
                ha="center", fontsize=7, color=INK)  # fmt: skip
    for e in mine:
        if e.revoked:
            start, end = when(e.registered), when(e.revoked)
            ax.plot([start, end], [row + 0.18] * 2, color=INK, linewidth=0.8)
            ax.plot([end], [row + 0.18], marker="X", markersize=6, color=INK,
                    markeredgecolor="white", markeredgewidth=0.6)  # fmt: skip
            ax.annotate(f"{e.agent_id} revoked {end:%d %b}", (end, row + 0.18), xytext=(5, 2),
                        textcoords="offset points", fontsize=7, color=INK)  # fmt: skip
ax.set_yticks(range(len(operators)))
ax.set_yticklabels(operators)
ax.set_ylim(-0.6, 3.3)
ax.set_xlim(datetime(2026, 1, 1), datetime(2027, 1, 20))
ax.xaxis.set_major_formatter(lambda x, _: "")
months = [datetime(2026, m, 1) for m in range(1, 13)] + [datetime(2027, 1, 1)]
ax.set_xticks(months)
ax.set_xticklabels([f"{m:%b}" if m.year == 2026 else "Jan 2027" for m in months])
ax.set_xlabel("2026: a dot is one agent's registration, 11 days apart; a cross is a revocation")
save(fig, args.out)
