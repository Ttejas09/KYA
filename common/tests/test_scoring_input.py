"""What the bank sends the scorer for a payment (common/scoring_input.py), and why a replay matches.

A padded visit stays small enough to score; bounding twice changes nothing (the bank bounds, then
the engine does); and the events are exactly those that had arrived when the payment was written.
"""

from __future__ import annotations

import json

from common.scoring_input import (
    POINTER_CAP,
    WINDOW_EVENTS,
    bounded,
    capped_pointers,
    scorer_input,
)


def event(n: int, kind: str, ms: int, **details) -> dict:
    e = {"session_id": "S-1", "event_id": f"e{n:05d}", "timestamp_ms": ms, "event_type": kind}
    e.update(details)
    return e


def mouse(n: int, ms: int, samples: int) -> dict:
    points = [{"dt_ms": 10, "x": 1, "y": 2}] * samples
    return event(n, "mouse_move", ms, mouse_move={"points": points})


def test_pointer_samples_are_capped_and_the_time_between_them_kept():
    events = [mouse(n, n, 200) for n in range(1, 21)]  # 4,000 samples, 40 s of movement
    thinned = capped_pointers(events)
    points = [p for e in thinned for p in e["mouse_move"]["points"]]
    assert len(points) <= POINTER_CAP
    assert sum(p["dt_ms"] for p in points) <= 4_000 * 10  # gaps carried, never invented


def test_a_long_visit_keeps_its_last_window_and_every_server_event():
    events = [event(1, "page_view", 1, page="/payees")]
    events += [event(n, "click", n, page="/x") for n in range(2, WINDOW_EVENTS + 500)]
    events.append(event(WINDOW_EVENTS + 500, "transaction", WINDOW_EVENTS + 500))
    kept, count = bounded(events)
    assert kept[0]["event_type"] == "page_view"  # the early page stays: the payee may come from it
    assert kept[-1]["event_type"] == "transaction"
    assert count == len(kept) == WINDOW_EVENTS + 1


def test_bounding_twice_changes_nothing():
    events = [event(1, "page_view", 1)] + [mouse(n, n, 50) for n in range(2, WINDOW_EVENTS + 200)]
    once, count = bounded(events)
    twice, again = bounded(once)
    assert twice == once and again == count


def test_the_scorer_is_sent_what_had_arrived_by_the_payment_and_no_more():
    log = [
        event(1, "page_view", 1_000),
        event(3, "click", 1_500),  # arrived after the payment, but sorts before it
        event(2, "transaction", 2_000),
        event(4, "payment_outcome", 2_100),
    ]
    sent = scorer_input(log, "e00002")
    assert [e["event_id"] for e in sent] == ["e00001", "e00002"]


def test_a_padded_visit_is_sent_at_a_size_the_scorer_takes():
    pad = [mouse(n, n, 200) for n in range(1, 2_001)]  # 400,000 samples
    log = [*pad, event(2_001, "transaction", 3_000)]
    sent = scorer_input(log, "e02001")
    assert len(json.dumps({"events": sent})) < 2 * 1024 * 1024
    assert sent[-1]["event_type"] == "transaction"
