"""Exactly what the scorer is sent for one payment: the events that had arrived, bounded in size.

How it works (design p.21, "bounded input"; contracts/EVENTS.md, arrival order):
1. **Arrived by then.** The bank numbers events as they arrive and sorts the finished log by
   time. `events_seen_by_scorer` keeps the events numbered up to the payment's own `transaction`
   event: what had reached the bank when the payment was written.
2. **Bounded.** Mouse samples are thinned to POINTER_CAP for the visit, keeping the time between
   kept samples. A visit still longer than WINDOW_EVENTS keeps its last window, plus every event
   the bank's server wrote (pages, outside content, signature checks, name checks, payments).
   Browser telemetry is cheap to send in bulk; without this, an agent could pad its own visit
   until the log was too large to score, and a block would fall back to the bank's step-up.
3. **One function for everyone.** The bank calls `scorer_input` before `POST /score`, the engine
   bounds again (the same rules, so nothing changes the second time), and replays for training
   and evaluation call `scorer_input` on the finished log. So the live decision and its replay
   read the same events and carry the same input hash.

Lives in common/ because the bank may not import engine/ (AGENTS.md §5).
"""

from __future__ import annotations

import math
from typing import Any

from common.contracts import events_seen_by_scorer

POINTER_CAP = 1_000  # pointer samples kept per visit
WINDOW_EVENTS = 3_000  # recorded visits so far have at most ~400 events
SERVER_TYPES = frozenset(
    {
        "page_view",
        "api_call",
        "transaction",
        "content_view",
        "bill_fetch",
        "agent_identity",
        "name_lookup",
        "probe_issued",
        "probe_response",
        "agent_challenge",
        "agent_reply",
    }
)


def capped_pointers(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Mouse samples thinned to POINTER_CAP for the visit. A dropped sample's time gap is added
    to the next kept one, so the time between kept samples stays true."""
    total = sum(len(e.get("mouse_move", {}).get("points", [])) for e in events)
    if total <= POINTER_CAP:
        return events
    step, n, carried, out = math.ceil(total / POINTER_CAP), 0, 0, []
    for e in events:
        if e["event_type"] != "mouse_move":
            out.append(e)
            continue
        kept = []
        for point in e["mouse_move"].get("points", []):
            carried += point.get("dt_ms", 0)
            if n % step == 0:
                kept.append({**point, "dt_ms": carried})
                carried = 0
            n += 1
        if kept:
            out.append({**e, "mouse_move": {**e["mouse_move"], "points": kept}})
    return out


def bounded(events: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int | None]:
    """The events the lanes read, and how many were kept if the log was windowed (else None).
    Bounding a bounded list changes nothing, so the bank and the engine can both apply it."""
    events = capped_pointers(events)
    if len(events) <= WINDOW_EVENTS:
        return events, None
    start = len(events) - WINDOW_EVENTS
    kept = [e for n, e in enumerate(events) if n >= start or e["event_type"] in SERVER_TYPES]
    return kept, len(kept)


def scorer_input(log: list[dict[str, Any]], transaction_event_id: str) -> list[dict[str, Any]]:
    """The events sent to `POST /score` for this payment: arrived by then, then bounded."""
    return bounded(events_seen_by_scorer(log, transaction_event_id))[0]
