"""The analyst console's feed (PLAN 5.1, console/AGENTS.md): one JSON line per decision, holding
the whole decision and a trust line, i.e. the trust score after each meaningful event of the
visit. Written only when demo mode turns it on (KYA_CONSOLE_FEED); off in every evaluation.

How the trust line is made: the visit's events up to the payment are cut into prefixes, each
ending at an event a person would notice (a page, a click, typed or pasted text, a note on
screen, a signature check, a payment). Each prefix is scored by the same engine on a view of the
store as of that prefix's own moment, in time order, *before* the real decision: the store only
moves forward, so the views can't be taken afterwards, and every point is point-in-time honest
(invariant 8). A prefix the store has moved past (an earlier payment of the same visit was
already decided later) or the engine refuses is simply left out. The trust line is display
only: it never changes the decision, and the scoring latency is timed after it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from common.state_store import StateStore
from engine import decision_time
from engine.score import decision_point, score

# Events worth a point on the line; mouse samples, scrolls and keystrokes would add thousands.
MARKS = {
    "page_view", "click", "form_submit", "transaction", "content_view", "input_change",
    "agent_identity", "api_call", "probe_response",
}  # fmt: skip
MAX_POINTS = 40  # enough to see the hijack moment; each point is one scoring call (~2 ms)


def trust_line(events: list[dict[str, Any]], store: StateStore) -> list[dict[str, Any]]:
    scored = decision_point(events)
    ends = [i + 1 for i, e in enumerate(scored) if e.get("event_type") in MARKS]
    if len(ends) > MAX_POINTS:  # keep the last one, thin the rest evenly
        step = len(ends) / MAX_POINTS
        ends = sorted({ends[int(k * step)] for k in range(MAX_POINTS - 1)} | {ends[-1]})
    start = scored[0]["timestamp_ms"]
    line = []
    for n in ends:
        prefix = scored[:n]
        try:
            moment = decision_time(prefix)
            d = score(prefix, store.view(moment))
        except Exception:  # display only: a refused or unreadable prefix is a gap, never a crash
            continue
        last = prefix[-1]
        line.append(
            {
                "t_s": round((last["timestamp_ms"] - start) / 1000, 1),
                "event_id": last.get("event_id"),
                "event_type": last.get("event_type"),
                "page": last.get("page"),
                "score": d["agent_trust_score"],
                "action": d["action"],
                "top_reason": d["reason_codes"][0] if d["reason_codes"] else None,
            }
        )
    return line


def append_feed(path: Path, record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as out:
        out.write(json.dumps(record, ensure_ascii=False, separators=(",", ":"), default=str) + "\n")
