"""Blast radius (design p.16; PLAN 3.17): the most a hijacked agent could still move under a
mandate before it expires, and how much of that could reach someone the customer never named.

How it works:
1. **The usable window** runs from the later of "now" and `valid_from` to the last millisecond
   before `expires_at` (a payment at `expires_at` is already expired: engine/mandate_rules.py).
2. **Two ceilings, and the smaller wins** (p.16):
   - the period cap over the calendar periods left (India time, contracts/MANDATE.md): the
     current period gives only what is left of its cap, every later one its whole cap;
   - the per-payment cap times the daily count over the days left: today gives only the
     payments left today, every later day the whole count.
   What is already spent comes from the mandate's counters (store item 6), so the figure shrinks
   as the mandate is used; at issuance nothing is spent.
3. **Bound payees shrink it** (B26, `docs/decisions/blast-radius.md`): a mandate that names its
   payees can only ever pay them, so a hijacker can move money but never to itself. All of it
   still counts as movable; none of it is at risk of reaching an outsider. A broad mandate (no
   payee list: any payee in its categories) puts everything movable at risk.

Limits are whole rupees; sums are kept in paise so they stay exact.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any


@dataclass(frozen=True)
class BlastRadius:
    movable_inr: float  # the most that could still move before expiry
    at_risk_inr: float  # of that, what could reach a payee the customer never named
    bound: bool  # the mandate names its payees
    periods_left: int  # calendar periods the usable window touches
    days_left: int  # India-time days the usable window touches


EPOCH_DAY = date(1970, 1, 1).toordinal()
IST_OFFSET_MS = 5 * 3_600_000 + 30 * 60_000
DAY_MS = 86_400_000


def _india_date(ms: int) -> date:
    """The India-time date of a moment, by plain day arithmetic: the operating system's clock
    calls refuse dates after the year 3000 on Windows, and a mandate may expire later than that
    (the format sets no last date). Past the calendar's end (year 9999) it stays on its last day,
    which no shorter window can reach anyway."""
    ordinal = EPOCH_DAY + (ms + IST_OFFSET_MS) // DAY_MS
    return date.fromordinal(min(max(ordinal, 1), date.max.toordinal()))


def periods_touched(period: str, first: date, last: date) -> int:
    """How many calendar periods (day, Monday-start week, month) run from `first` to `last`."""
    if period == "day":
        return (last - first).days + 1
    if period == "week":
        return (last.toordinal() - last.weekday() - first.toordinal() + first.weekday()) // 7 + 1
    if period == "month":
        return (last.year - first.year) * 12 + last.month - first.month + 1
    raise ValueError(f"unknown mandate period {period!r}")


def blast_radius(
    mandate: dict[str, Any], at_ms: int, paid_today: int = 0, spent_paise: int = 0
) -> BlastRadius:
    """The figure as of `at_ms`, for a well-formed mandate (check `mandate_problems` first).
    `paid_today` and `spent_paise` are what its counters already hold for that day and period."""
    bound = bool(mandate["allowed_payees"])
    start, last = max(at_ms, mandate["valid_from"]), mandate["expires_at"] - 1
    if start > last:  # expired: nothing more can move
        return BlastRadius(0.0, 0.0, bound, 0, 0)
    if at_ms < mandate["valid_from"]:  # not yet usable: nothing spent in its first day or period
        paid_today, spent_paise = 0, 0
    first_day, last_day = _india_date(start), _india_date(last)
    days = (last_day - first_day).days + 1
    periods = periods_touched(mandate["period"], first_day, last_day)
    period_cap = mandate["max_total_per_period"] * 100
    per_payment = mandate["max_amount_per_txn"] * 100
    per_day = mandate["max_txn_per_day"]
    by_period = max(period_cap - spent_paise, 0) + period_cap * (periods - 1)
    by_day = per_payment * max(per_day - paid_today, 0) + per_payment * per_day * (days - 1)
    movable = min(by_period, by_day) / 100
    return BlastRadius(movable, 0.0 if bound else movable, bound, periods, days)
