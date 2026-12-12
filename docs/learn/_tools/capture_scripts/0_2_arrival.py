"""Book 0, chapter 0.2: arrival order, on golden G02 plus one made-up late event.

This is the books' own script. It adds one mouse_move to G02's log, numbered e016 because it
reached the bank after the payment (e014) and its outcome (e015), but stamped 900 ms before
the payment, as a telemetry batch sent late would be. The bank sorts its finished log by
timestamp, so the late event sorts before the payment. Cutting that log "up to the payment"
keeps it; events_seen_by_scorer() keeps only what had arrived when the payment was scored.
The added event is invented for this demonstration; G02 itself has no late event.
"""

import sys
from pathlib import Path

from common.contracts import events_seen_by_scorer, read_log, session_problems

sys.stdout.reconfigure(encoding="utf-8")
log = read_log(Path("contracts/golden/G02_legit_agent_in_mandate/log.json"))
payment = next(e for e in log if e["event_id"] == "e014")
late = {
    "session_id": "G-0002",
    "event_id": "e016",
    "timestamp_ms": payment["timestamp_ms"] - 900,
    "event_type": "mouse_move",
    "page": "/bills/confirm",
    "mouse_move": {"points": [{"dt_ms": 0, "x": 640, "y": 410}]},
}
finished = sorted([*log, late], key=lambda e: e["timestamp_ms"])  # as the bank writes it
print("finished log:", session_problems(finished) or "valid")
print("last six, in time order:", " ".join(e["event_id"] for e in finished[-6:]))

cut = finished[: finished.index(payment) + 1]
seen = events_seen_by_scorer(finished, "e014")
print(f"cut at the payment:    {len(cut)} events, ends", " ".join(e["event_id"] for e in cut[-5:]))
print(
    f"events_seen_by_scorer: {len(seen)} events, ends", " ".join(e["event_id"] for e in seen[-5:])
)
