"""Book 2, chapter 2.6: a padded visit, bounded by scorer_input and still blocked.

This is the books' own script. It takes golden G04 (an agent paying outside its mandate; the
payee came from a payment-request note on /requests) and slips browser junk in after that note
until the log holds 30,000 events: keystrokes, and mouse batches of 10 samples each. Events are
renumbered in arrival order, as the bank numbers them. It then calls common/scoring_input.py's
scorer_input, as the bank does before POST /score, and scores what would be sent with the
golden's own store facts (engine/tests/golden_store.py). The padding is invented for this
demonstration. Nothing is written.
"""

import json
from pathlib import Path

from common.scoring_input import POINTER_CAP, WINDOW_EVENTS, scorer_input
from engine.score import score
from engine.tests.golden_store import golden_view

TOTAL = 30_000
folder = next(Path("contracts/golden").glob("G04*"))
log = json.loads((folder / "log.json").read_text("utf-8"))
facts = json.loads((folder / "expected.json").read_text("utf-8"))["store_facts"]

note = next(n for n, e in enumerate(log) if e["event_type"] == "content_view")
at = log[note]["timestamp_ms"]
base = {"session_id": log[0]["session_id"], "timestamp_ms": at, "page": "/requests"}
junk = []
for n in range(TOTAL - len(log)):
    if n % 2:
        junk.append({**base, "event_type": "keystroke", "keystroke": {"dwell_ms": 80}})
    else:
        points = [{"dt_ms": 16, "x": 1.0, "y": 2.0}] * 10
        junk.append({**base, "event_type": "mouse_move", "mouse_move": {"points": points}})
padded = [*log[: note + 1], *junk, *log[note + 1 :]]
padded = [{**e, "event_id": f"e{n:05d}"} for n, e in enumerate(padded, start=1)]
pay = next(e for e in padded if e["event_type"] == "transaction")


def samples(events: list[dict]) -> int:
    return sum(len(e.get("mouse_move", {}).get("points", [])) for e in events)


def size_kb(events: list[dict]) -> int:
    return len(json.dumps({"events": events})) // 1024


sent = scorer_input(padded, pay["event_id"])
print(f"caps: {POINTER_CAP:,} pointer samples, a window of {WINDOW_EVENTS:,} events")
print(f"padded log: {len(padded):,} events, {samples(padded):,} samples, {size_kb(padded):,} KB")
print(f"sent:       {len(sent):,} events, {samples(sent):,} samples, {size_kb(sent):,} KB")
print("first sent:", [e["event_type"] for e in sent[:4]])
print("last sent: ", sent[-1]["event_type"])

decision = score(sent, golden_view(facts, sent))
print("action on what was sent:", decision["action"])
print("codes:", sorted(i["code"] for i in decision["details"]["evidence"]))
windowed = next(i for i in decision["details"]["evidence"] if i["code"] == "LOG_WINDOWED")
print("LOG_WINDOWED says:", windowed["text"])
