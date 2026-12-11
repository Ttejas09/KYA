"""Runtime safety of the scoring path: readable input, bounded input, lane budgets, audit (p.21-22).

How it works:
- **A quick readability check** (`log_problem`). Full schema validation takes about 170 ms on a
  400-event visit, above the whole 100 ms limit, so it happens when events are *written*: the
  bank checks every event against the contract before logging it (bank/app/logger.py), and
  `kya.py merge` checks every log again. The scorer only checks what it needs to find the
  decision moment: a list of objects, each with an id, a whole-millisecond time and a known type.
- **Bounded input** (`bounded`, design p.21). Pointer samples are thinned to a fixed cap
  (POINTER_CAP), keeping the time between kept samples. A log still longer than WINDOW_EVENTS is
  scored on its last window, plus every event the bank's server wrote (pages, third-party text,
  signature checks, name checks, bills, payments): otherwise a visit padded with junk could push
  the page where the payee came from out of the window. The ledger then says so (LOG_WINDOWED).
- **Lane budgets** (design p.22). Python can't stop a running function safely, so each lane is
  timed and judged when it finishes. A lane over LANE_BUDGET_MS is degraded: its evidence counts
  as unavailable (0 points), which forces at least a step-up. Its rule findings still stand,
  points and all: a rule result is a fact, and a slow lane must never turn a block into a
  step-up (invariant 2).
- **The audit record** (`audit_record`, design p.21): the input's hash, the versions, each lane's
  time and which lanes overran, and the answer. A replay passes the recorded overruns back in
  (`replay_overruns`), so it gives the same output even on a faster or slower machine.
"""

from __future__ import annotations

import math
from typing import Any

from common.contracts import event_types

LANE_BUDGET_MS = 10.0  # p.21's targets are about 1 ms a lane; 10 ms leaves room for a GC pause
POINTER_CAP = 1_000  # pointer samples kept per visit
WINDOW_EVENTS = 3_000  # recorded visits so far have at most ~400 events
KNOWN_TYPES = frozenset(event_types("extended"))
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


def log_problem(log: Any) -> str | None:
    """What makes this log unusable for finding the decision moment; None if it is usable."""
    if not isinstance(log, list) or not log:
        return "a log is a non-empty list of events"
    for n, e in enumerate(log):
        if not isinstance(e, dict):
            return f"event {n} is not an object"
        ms = e.get("timestamp_ms")
        if isinstance(ms, bool) or not isinstance(ms, int):
            return f"event {n} has no whole-millisecond timestamp_ms"
        if not isinstance(e.get("event_id"), str) or e.get("event_type") not in KNOWN_TYPES:
            return f"event {n} has no event_id or an unknown event_type"
        details = e.get(e["event_type"])
        if details is not None and not isinstance(details, dict):
            return f"event {n}: its {e['event_type']} details are not an object"
    return None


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
    """The events the lanes read, and how many were kept if the log was windowed (else None)."""
    events = capped_pointers(events)
    if len(events) <= WINDOW_EVENTS:
        return events, None
    start = len(events) - WINDOW_EVENTS
    kept = [e for n, e in enumerate(events) if n >= start or e["event_type"] in SERVER_TYPES]
    return kept, len(kept)


def over_budget(found: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A slow lane's evidence: unavailable, except its rule findings, which stand as found."""
    return [i if i["min_action"] else {**i, "points": 0, "available": False} for i in found]


def audit_record(
    decision: dict[str, Any], lane_ms: dict[str, float], overruns: list[str]
) -> dict[str, Any]:
    """One line of the audit log: enough to find the input again and replay the decision."""
    d = decision["details"]
    return {
        "input_sha256": d["input_sha256"],
        "scored_event_id": d["scored_event_id"],
        "versions": d["versions"],
        "lane_ms": lane_ms,
        "overruns": overruns,
        "action": decision["action"],
        "agent_trust_score": decision["agent_trust_score"],
        "reason_code_ids": d["reason_code_ids"],
        "degraded": d["degraded"],
        "scoring_latency_ms": decision["scoring_latency_ms"],
    }
