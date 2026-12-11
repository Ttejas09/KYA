"""The latency harness runs on every change (PLAN 2.14): the goldens, scored as the service
scores them, stay inside the design's budget (p.21: p95 <= 30 ms, never 100 ms), every row of the
p.21 table is reported, and the input bound keeps a 30,000-event visit at the bound's size.

Timing checks are deliberately coarse (the budget, not today's numbers), so a busy laptop doesn't
fail them; `python kya.py latency` gives the real figures.
"""

from __future__ import annotations

import pytest

import evaluation.latency as latency
from common.scoring_input import POINTER_CAP, WINDOW_EVENTS
from evaluation.latency import GOLDEN, LIMIT_MS, STEPS, TARGET_P95_MS, padded_g04, run

GOLDEN_LOGS = sorted(GOLDEN.glob("G*/log.json"))


@pytest.fixture(scope="module")
def result():
    return run(GOLDEN_LOGS, repeat=3)


def test_the_goldens_are_scored_within_the_budget(result):
    assert result["visits"] >= 8  # every golden with a payment
    assert result["total_ms"]["p95"] <= TARGET_P95_MS
    assert result["total_ms"]["max"] < LIMIT_MS
    assert result["meets_target"]


def test_every_row_of_the_design_table_is_reported_and_unbuilt_ones_say_so(result):
    rows = {row["step"]: row for row in result["steps"]}
    assert list(rows) == [name for name, *_ in STEPS]
    for name, _, written, key in STEPS:
        assert rows[name]["target"] == written
        if key is None:
            assert rows[name]["measured"] == "not built"  # never reported as zero
        else:
            assert rows[name]["p95_ms"] >= 0


def test_the_report_names_its_machine(result):
    assert result["machine"]["cpu"] and result["machine"]["python"]


def test_every_golden_is_decided_now_the_actor_lane_exists(result):
    # G08, G10 and G11 have no payment: before model A (PLAN 2.8) they had too few reasons.
    assert result["skipped"] == []
    assert result["visits"] == len(GOLDEN_LOGS)


def test_a_refused_visit_is_listed_with_its_reason_not_dropped(monkeypatch):
    real = latency.score_with_timings

    def refuse_g08(events, view, *args, **kwargs):
        if events[0]["session_id"] == "G-0008":
            raise ValueError("fewer than 3 reasons for this decision")
        return real(events, view, *args, **kwargs)

    monkeypatch.setattr(latency, "score_with_timings", refuse_g08)
    logs = [p for p in GOLDEN_LOGS if p.parent.name[:3] in ("G04", "G08")]
    report = run(logs, repeat=1)
    assert report["skipped"] == [
        {"visit": "G08_credential_stuffing", "why": "fewer than 3 reasons for this decision"}
    ]
    assert report["visits"] == 1


def test_a_huge_visit_is_cut_to_the_input_bound(result):
    sent = {row["visit"]: row["events_sent"] for row in result["padded"]}
    assert max(sent.values()) <= WINDOW_EVENTS
    assert len(padded_g04(30_000).events) == WINDOW_EVENTS
    assert all(row["max"] < LIMIT_MS for row in result["padded"])


def test_padding_reaches_both_bounds():
    # Half the padding is mouse moves, thinned to the pointer cap; half is keystrokes, which only
    # the window cuts. 3,000 pads give 1,500 of each: the mouse moves are thinned, nothing cut.
    visit = padded_g04(3_000)
    moves = sum(e["event_type"] == "mouse_move" for e in visit.events)
    assert moves <= POINTER_CAP < 1_500
    assert visit.raw_events > len(visit.events)
