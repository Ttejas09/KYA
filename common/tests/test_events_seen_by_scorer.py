"""What the scorer saw for a payment: the visit's events that had arrived by then (EVENTS.md).

The bank numbers events as they arrive (e0001, e0002 ...) but writes the log sorted by time,
so replays must use the numbers, not the order in the file.
"""

from __future__ import annotations

import pytest

from common.contracts import arrival_number, events_seen_by_scorer


def event(number: int, ms: int, kind: str = "click") -> dict:
    return {
        "session_id": "S-1",
        "event_id": f"e{number:04d}",
        "timestamp_ms": ms,
        "event_type": kind,
    }


def test_a_late_telemetry_batch_is_not_part_of_what_the_scorer_saw():
    # e0004 is a browser event from just before the payment that reached the bank after it.
    log = [event(1, 100), event(2, 200), event(4, 250), event(3, 300, "transaction")]
    seen = events_seen_by_scorer(log, "e0003")
    assert [e["event_id"] for e in seen] == ["e0001", "e0002", "e0003"]


def test_each_payment_of_a_visit_gets_its_own_cut():
    log = [
        event(1, 100),
        event(2, 200, "transaction"),
        event(3, 210, "payment_outcome"),
        event(4, 400),
        event(5, 500, "transaction"),
    ]
    assert [e["event_id"] for e in events_seen_by_scorer(log, "e0002")] == ["e0001", "e0002"]
    assert len(events_seen_by_scorer(log, "e0005")) == 5


def test_goldens_three_digit_ids_follow_the_same_rule():
    assert arrival_number("e042") == arrival_number("e0042") == 42


@pytest.mark.parametrize("bad", ["x0001", "e", "e12a", "", None, 7])
def test_an_id_without_an_arrival_number_is_refused(bad):
    with pytest.raises(ValueError):
        arrival_number(bad)
