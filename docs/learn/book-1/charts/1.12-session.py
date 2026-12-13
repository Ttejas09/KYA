"""Book 1, chapter 1.12: two quick sessions of customer C1016, and what a profile at T counts.

Built by our own code at the pin (simulation/principals/world.py and history.py, fixed seed):
C1016's sessions 112 and 113 on 27 Jun 2026. Times are seconds after the first payment.
Nothing is measured: the world is generated.
"""

from chart_style import INK, JADE, MUTED, SUBTLE, chart_args, figure, require_pinned_tree, save

args = chart_args()
require_pinned_tree(args.pin)
from simulation.principals.history import build_history, profile_of  # noqa: E402
from simulation.principals.world import build_world  # noqa: E402

history, _ = build_history(build_world())
mine = [s for s in history if s["principal_id"] == "C1016"]
first = next(s for s in mine if s["session_id"] == "H-C1016-00112")
second = next(s for s in mine if s["session_id"] == "H-C1016-00113")
zero = first["payments"][0]["ms"]
T = second["payments"][0]["ms"]  # the moment the second payment is decided
assert second["start_ms"] == zero + 1_000  # opened 1 s after the previous payment, not earlier
assert first["end_ms"] >= T  # the first visit hasn't ended when the second payment is decided
counted = profile_of("C1016", mine, T)["sessions"]
assert counted == sum(s["end_ms"] < T for s in mine)


def sec(ms: int) -> float:
    return (ms - zero) / 1000


fig, ax = figure(150, 40)
ax.grid(axis="y", visible=False)
for row, s, name in ((1, first, "first session"), (0, second, "second session")):
    ax.plot([sec(s["start_ms"]), sec(s["end_ms"])], [row, row], color=JADE, linewidth=5,
            solid_capstyle="butt")  # fmt: skip
    pay = sec(s["payments"][0]["ms"])
    ax.plot([pay], [row], marker="o", markersize=5.5, color=INK, markeredgecolor="white")
    ax.annotate(f"opens {sec(s['start_ms']):+.0f} s", (sec(s["start_ms"]), row), xytext=(0, 7),
                textcoords="offset points", ha="left", fontsize=7, color=INK)  # fmt: skip
    ax.annotate(f"pays {pay:+.0f} s", (pay, row), xytext=(0, -12), textcoords="offset points",
                ha="center", fontsize=7, color=INK)  # fmt: skip
    ax.annotate(f"ends {sec(s['end_ms']):+.0f} s", (sec(s["end_ms"]), row), xytext=(3, 6),
                textcoords="offset points", ha="left", fontsize=7, color=INK)  # fmt: skip
ax.axvline(sec(T), color=SUBTLE, linewidth=0.8, linestyle=(0, (3, 2)))
note = "T: the second payment\nis decided; neither\nsession has ended"
ax.text(sec(T) + 1.5, 0.45, note, fontsize=7, color=MUTED, va="center")
ax.set_yticks([0, 1])
ax.set_yticklabels(["second session", "first session"])
ax.set_ylim(-0.6, 1.6)
ax.set_xlim(sec(first["start_ms"]) - 5, sec(second["end_ms"]) + 25)
ax.set_xlabel("Seconds after the first payment (27 Jun 2026, India time)")
save(fig, args.out)
