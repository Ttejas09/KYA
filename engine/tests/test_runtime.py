"""Runtime safety (engine/runtime.py, design p.21-22): readable input, bounded input, lane
budgets and replays from the audit record. Each test starts from a golden session."""

from __future__ import annotations

import copy
import json
import time

import pytest

from common.contracts import decision_problems
from engine.lanes import LANES
from engine.runtime import POINTER_CAP, WINDOW_EVENTS, audit_record, capped_pointers, log_problem
from engine.score import replay_problems, score_with_timings
from engine.tests.golden_store import golden_view
from engine.tests.test_goldens import GOLDEN


def golden(prefix: str) -> tuple[list[dict], dict]:
    folder = next(f for f in GOLDEN if f.name.startswith(prefix))
    expected = json.loads((folder / "expected.json").read_text("utf-8"))
    return json.loads((folder / "log.json").read_text("utf-8")), expected["store_facts"]


def decide(log, facts, **kwargs):
    return score_with_timings(log, golden_view(facts, log), **kwargs)


def codes(decision: dict) -> set[str]:
    return {i["code"] for i in decision["details"]["evidence"]}


# --- readable input ---------------------------------------------------------------------------
def test_every_golden_log_is_readable():
    for folder in GOLDEN:
        assert log_problem(json.loads((folder / "log.json").read_text("utf-8"))) is None


@pytest.mark.parametrize(
    "change",
    [
        lambda log: [],
        lambda log: [*log, "not an event"],
        lambda log: [{**log[0], "timestamp_ms": 1.5}, *log[1:]],
        lambda log: [{**log[0], "timestamp_ms": True}, *log[1:]],
        lambda log: [{**log[0], "event_type": "teleport"}, *log[1:]],
        lambda log: [{**log[0], "page_view": "a string"}, *log[1:]],
    ],
)
def test_an_unreadable_log_is_refused_not_guessed_at(change):
    log, facts = golden("G01")
    broken = change(copy.deepcopy(log))
    assert log_problem(broken) is not None
    if broken:
        with pytest.raises(ValueError, match="unreadable log"):
            score_with_timings(broken, golden_view(facts, log))  # the view from the good log


# --- bounded input ----------------------------------------------------------------------------
def test_pointer_samples_are_thinned_and_keep_their_timing():
    move = {"session_id": "S", "event_id": "m", "timestamp_ms": 0, "event_type": "mouse_move"}
    events = [
        {
            **move,
            "event_id": f"m{n}",
            "mouse_move": {"points": [{"dt_ms": 4, "x": n, "y": 0}] * 200},
        }
        for n in range(25)  # 5,000 samples
    ]
    thinned = capped_pointers(events)
    kept = [p for e in thinned for p in e["mouse_move"]["points"]]
    assert len(kept) <= POINTER_CAP
    assert sum(p["dt_ms"] for p in kept) == 4 * (5 * (len(kept) - 1) + 1)  # gaps carried over


def test_a_padded_visit_is_windowed_but_keeps_the_page_its_payee_came_from():
    log, facts = golden("G03")  # the electricity-bill hijack: the payee came from flagged text
    pad = {**log[1], "event_type": "keystroke", "keystroke": {"dwell_ms": 80, "flight_ms": 120}}
    for name in ("page", "page_view", "input_change"):
        pad.pop(name, None)
    junk = [{**pad, "event_id": f"x{n:05d}"} for n in range(WINDOW_EVENTS + 500)]
    padded = [log[0], *junk, *log[1:]]
    decision, _, _ = decide(padded, facts)
    assert decision_problems(decision) == []
    assert {"LOG_WINDOWED", "PAYEE_FROM_FLAGGED_CONTENT", "INJECTION_EXPOSURE"} <= codes(decision)


# --- lane budgets -----------------------------------------------------------------------------
def test_a_slow_lane_is_degraded_but_its_rule_floor_still_blocks(monkeypatch):
    log, facts = golden("G04")  # payments outside the mandate: authority's block floor
    authority = LANES["authority"]

    def slow(session, view):
        time.sleep(0.02)  # 20 ms, over the 10 ms budget
        return authority(session, view)

    monkeypatch.setitem(LANES, "authority", slow)
    decision, lane_ms, overruns = decide(log, facts)
    assert overruns == ["authority"] and lane_ms["authority"] > 10
    assert "authority" in decision["details"]["degraded"]
    assert decision["action"] == decision["details"]["hard_floor"] == "block"
    assert decision_problems(decision) == []
    others = [i for i in decision["details"]["evidence"] if i["lane"] == "authority"]
    assert all(i["available"] or not i["min_action"] for i in others)
    assert all(i["points"] == 0 for i in others if not i["min_action"])


# --- replay from the audit record -------------------------------------------------------------
def test_a_decision_replays_to_the_same_output_from_its_audit_record():
    log, facts = golden("G04")
    decision, lane_ms, overruns = decide(log, facts)
    record = audit_record(decision, lane_ms, overruns)
    assert replay_problems(record, log, golden_view(facts, log)) == []


def test_a_replay_repeats_a_recorded_overrun_even_on_a_faster_machine():
    log, facts = golden("G02")
    decision, lane_ms, _ = decide(log, facts, replay_overruns=["context"])  # as if it overran
    record = audit_record(decision, lane_ms, ["context"])
    assert "context" in record["degraded"]
    assert replay_problems(record, log, golden_view(facts, log)) == []


def test_a_replay_notices_a_different_answer():
    log, facts = golden("G04")
    decision, lane_ms, overruns = decide(log, facts)
    record = {**audit_record(decision, lane_ms, overruns), "action": "allow"}
    assert replay_problems(record, log, golden_view(facts, log)) == [
        "action: 'allow' then, 'block' now"
    ]
