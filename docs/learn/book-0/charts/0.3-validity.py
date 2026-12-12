"""Book 0, chapter 0.3: the example mandate's validity window and its calendar periods.

Reads contracts/examples/mandate.example.json at the pin and asks our own code which calendar
periods the window touches (common/state_items.py period_id) and how much could move in it
(common/blast_radius.py). Computed by our code at the pinned commit, not measured.
"""

from datetime import datetime, timedelta, timezone

import matplotlib.dates as mdates
from chart_style import (
    INK,
    JADE,
    LINE,
    MUTED,
    SUBTLE,
    chart_args,
    figure,
    git_json,
    require_pinned_tree,
    save,
)

args = chart_args()
require_pinned_tree(args.pin)
from common.blast_radius import blast_radius  # noqa: E402  (the pinned code, checked above)
from common.state_items import period_id  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))  # India time, as contracts/MANDATE.md says
mandate = git_json(args.pin, "contracts/examples/mandate.example.json")


def india(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, IST)


def month_start(pid: str) -> datetime:  # "month:2025-12" -> 1 Dec 2025, 00:00 India time
    year, month = (int(x) for x in pid.split(":")[1].split("-"))
    return datetime(year, month, 1, tzinfo=IST)


def next_month(moment: datetime) -> datetime:
    return datetime(moment.year + moment.month // 12, moment.month % 12 + 1, 1, tzinfo=IST)


start, end = india(mandate["valid_from"]), india(mandate["expires_at"])
# Every calendar period from the one holding valid_from to the one holding the last millisecond
# before expires_at (a payment at expires_at is already expired).
periods = [period_id(mandate["period"], mandate["valid_from"])]
last_pid = period_id(mandate["period"], mandate["expires_at"] - 1)
while periods[-1] != last_pid:
    following = next_month(month_start(periods[-1]))
    periods.append(period_id(mandate["period"], int(following.timestamp() * 1000)))
radius = blast_radius(mandate, mandate["valid_from"])
cap = mandate["max_total_per_period"]

fig, ax = figure(150, 46)
rows = ["valid_from to expires_at"] + [f"period {pid}" for pid in periods]
y = list(range(len(rows)))[::-1]
ax.barh(y[0], end - start, left=start, height=0.5, color=JADE)
ax.text(
    start + (end - start) / 2,
    y[0],
    f"{start:%d %b %Y %H:%M} to {end:%d %b %Y %H:%M}, India time",
    ha="center",
    va="center",
    color="white",
    fontsize=7.2,
)
for row, pid in zip(y[1:], periods, strict=True):
    first = month_start(pid)
    last = next_month(first)
    ax.barh(row, last - first, left=first, height=0.5, color=LINE, edgecolor=SUBTLE, linewidth=0.6)
    ax.text(
        first + (last - first) / 2,
        row,
        f"up to ₹{cap:,} in this calendar month",
        ha="center",
        va="center",
        color=INK,
        fontsize=7.2,
    )
for moment in (start, end):
    ax.axvline(moment, color=SUBTLE, linewidth=0.6, linestyle=(0, (2, 2)))
ax.set_yticks(y, rows)
ax.set_ylim(-0.6, len(rows) - 0.4)
ax.set_xlim(month_start(periods[0]) - timedelta(days=2), next_month(month_start(periods[-1])))
ax.xaxis.set_major_locator(mdates.DayLocator(bymonthday=[1, 11, 21], tz=IST))
ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b", tz=IST))
ax.grid(axis="y", visible=False)
ax.tick_params(axis="y", length=0)
ax.set_title(
    f"Most that could move before expiry: ₹{radius.movable_inr:,.0f} "
    f"({radius.periods_left} periods × ₹{cap:,})",
    loc="left",
    fontsize=7.5,
    color=MUTED,
)
save(fig, args.out)
