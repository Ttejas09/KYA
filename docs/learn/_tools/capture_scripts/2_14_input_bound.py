"""Chapter 2.14: what the input bound sends to the scorer when golden G04 is padded (read-only).

The books' own script. It pads G04 with telemetry exactly as the latency harness does
(evaluation/latency/__init__.py, padded_g04: half mouse moves of 20 samples each, half
keystrokes) and counts what common/scoring_input.py lets through. Nothing is timed or written.
"""

import json

from common.scoring_input import POINTER_CAP, SERVER_TYPES, WINDOW_EVENTS
from evaluation.latency import GOLDEN, PADDED_LENGTHS, padded_g04

g04 = json.loads(next(GOLDEN.glob("G04*")).joinpath("log.json").read_text("utf-8"))
print(f"G04 on its own: {len(g04)} events")
print(f"POINTER_CAP {POINTER_CAP:,} samples, WINDOW_EVENTS {WINDOW_EVENTS:,} events")
print(f"{'padding':>8} {'in':>7} {'sent':>6} {'mouse':>6} {'samples':>8} {'keys':>6} {'server':>7}")
for length in PADDED_LENGTHS:
    visit = padded_g04(length)
    sent = visit.events
    moves = [e for e in sent if e["event_type"] == "mouse_move"]
    samples = sum(len(e["mouse_move"]["points"]) for e in moves)
    keys = sum(e["event_type"] == "keystroke" for e in sent)
    server = sum(e["event_type"] in SERVER_TYPES for e in sent)
    print(
        f"{length:>8,} {visit.raw_events:>7,} {len(sent):>6,} {len(moves):>6,} {samples:>8,}"
        f" {keys:>6,} {server:>7,}"
    )
