"""Book 0, chapter 0.7: the point-in-time rule on a time line, decided by our own store.

Every mark on the two lower rows is a real call to StateStore.view() in common/state_store.py at
the pin (built in step 2.6 to the 0.7 spec): a dot where it handed out a view, a cross where it
raised FutureWriteError. The moments are made up (T = 1,000,000 ms); nothing is measured.
"""

from chart_style import INK, JADE, MUTED, SUBTLE, chart_args, figure, require_pinned_tree, save

args = chart_args()
require_pinned_tree(args.pin)
from common.state_store import FutureWriteError, StateStore, Write  # noqa: E402

T, S = 1_000_000, 1_000


def biller(ms: int, payee: str) -> Write:
    return Write(ms, "beneficiaries", "C0101", "billers", "include", payee, "seed")


def answered(store: StateStore, ms: int) -> bool:
    try:
        store.view(ms)
    except FutureWriteError:
        return False
    return True


store = StateStore()
store.schedule([biller(T - 60 * S, "bbps:citypower/123456789")])
store.schedule([biller(T + 60 * S, "bbps:citypower/987654321")])
first = [(0, answered(store, T))]
store.apply([Write(T + 30 * S, "profile", "C0101", "sessions", "add", 1, "a visit")])
second = [(s, answered(store, T + s * S)) for s in (0, 30, 40)]

WRITES, FIRST, SECOND = 2.0, 1.0, 0.0
fig, ax = figure(160, 56)
ax.set_xlim(-80, 80)
ax.set_ylim(-0.75, 2.75)
ax.set_yticks([WRITES, FIRST, SECOND])
ax.set_yticklabels(
    [
        "Writes, at their\neffective_ms",
        "Views asked before\nthe visit ended",
        "Views asked after\nthe T+30 s write",
    ]
)
ax.grid(axis="y", visible=False)
ax.set_xlabel("Seconds after T (a made-up moment)")
ax.axvline(0, color=SUBTLE, linewidth=0.6, linestyle=(0, (2, 2)))

for at, in_store, label in [
    (-60, True, "seed: biller registered"),
    (30, True, "a visit ended:\nupdate applied"),
    (60, False, "seed: second biller,\nstill queued"),
]:
    face = JADE if in_store else "white"
    ax.plot([at], [WRITES], marker="D", markersize=5, color=JADE, markerfacecolor=face)
    ax.annotate(label, (at, WRITES), xytext=(0, 7), textcoords="offset points", ha="center",
                fontsize=7, color=INK)  # fmt: skip


def mark(row: float, s: int, ok: bool, beside: bool = False) -> None:
    """One call to view(): a dot if it answered, a cross if it was refused."""
    offset, align = ((7, -3), "left") if beside else ((0, 7), "center")
    if ok:
        ax.plot([s], [row], marker="o", markersize=5.5, color=INK, markeredgecolor="white")
        ax.plot([-80, s], [row - 0.25] * 2, color=MUTED, linewidth=0.8)  # what it answers from
    else:
        ax.plot([s], [row], marker="X", markersize=6.5, color=INK, markeredgecolor="white")
    moment = "T" if s == 0 else f"T+{s} s"
    ax.annotate(f"view({moment}): {'answered' if ok else 'refused'}", (s, row), xytext=offset,
                textcoords="offset points", ha=align, fontsize=7, color=INK)  # fmt: skip


for s, ok in first:
    mark(FIRST, s, ok)
for s, ok in second:
    mark(SECOND, s, ok, beside=s == 40)
ax.text(-78, FIRST - 0.48, "the line under a dot: the writes its view can see", fontsize=7,
        color=MUTED)  # fmt: skip
save(fig, args.out)
