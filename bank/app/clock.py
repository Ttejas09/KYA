"""The bank's clock: real time, or a simulated moment that then runs at normal speed (PLAN 2.1).

The run orchestrator puts every run on a simulated timeline that starts on 1 Nov 2026. The
bank seed's clock_start_ms says which moment the run begins at (contracts/BANK_SEED.md). From
then on the clock ticks in real time, so the gaps between a visitor's actions, which the actor
lane reads, are exactly as they happened.

Everything that stamps a time reads this clock: server events, the gateway's signature and
registry checks (a revocation shows only after it happened), the dates on pages, and the
browser's events too, because telemetry.js sets its clock from the bank's (/api/time).

One bank process serves one run, so the clock is per process. create_app() sets it from the
seed every time it builds an app, so tests that build apps one after another never inherit
another app's clock.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

INDIA = timezone(timedelta(hours=5, minutes=30), "IST")

_offset_ms = 0  # simulated time minus real time; 0 = the real clock


def start_clock(clock_start_ms: int | None) -> None:
    """Make now_ms() read clock_start_ms at this moment, then tick on; None = the real clock."""
    global _offset_ms
    _offset_ms = 0 if clock_start_ms is None else clock_start_ms - int(time.time() * 1000)


def offset_ms() -> int:
    """How far the bank's clock is from real time (0 for the real clock)."""
    return _offset_ms


def now_ms() -> int:
    """Milliseconds since 1970 on the bank's clock."""
    return int(time.time() * 1000) + _offset_ms


def india_time(ms: int | None = None) -> datetime:
    """The bank's clock (or the moment ms) as India time, for dates shown on pages."""
    return datetime.fromtimestamp((now_ms() if ms is None else ms) / 1000, INDIA)
