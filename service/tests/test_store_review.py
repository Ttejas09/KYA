"""One test per problem the independent review of the state store and service found (2026-12-11).

Each test fails on the code before the fix. Helpers come from test_service.py, fixtures from
conftest.py.
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from common.scoring_input import scorer_input
from common.state_store import read_journal
from jobs.state_seed import runs_start_ms
from service.app import MAX_BODY_BYTES, create_app, start_moment
from service.tests.test_service import HOUR_MS, STATE_DIR, codes, golden_log, needs_world, shifted


def renumbered(events: list[dict]) -> list[dict]:
    """Event ids in arrival order, as the bank numbers them."""
    return [{**e, "event_id": f"e{n:05d}"} for n, e in enumerate(events, start=1)]


def padded(log: list[dict], batches: int) -> list[dict]:
    """The visit with `batches` mouse batches of 200 samples sent before its payment: contract
    valid telemetry that any agent can send in bulk."""
    first = log[0]["timestamp_ms"]
    pad = [
        {
            "session_id": log[0]["session_id"],
            "event_id": "pad",
            "timestamp_ms": first - batches + n,
            "event_type": "mouse_move",
            "page": "/dashboard",
            "mouse_move": {"points": [{"dt_ms": 16, "x": 1.0, "y": 2.0}] * 200},
        }
        for n in range(batches)
    ]
    return renumbered(pad + log)


@needs_world
def test_a_visit_padded_with_telemetry_is_still_blocked(client):
    # Review finding 1: 700 padding batches made G04's body too large (413), and the bank's
    # client turned that into step-up. The bank now sends scorer_input(): bounded, so it fits.
    log = padded([e for e in golden_log("G04") if e["event_type"] != "payment_outcome"], 700)
    assert len(json.dumps({"events": log}).encode()) > MAX_BODY_BYTES  # what used to be sent
    tx = [e for e in log if e["event_type"] == "transaction"][-1]
    sent = scorer_input(log, tx["event_id"])
    assert len(json.dumps({"events": sent}).encode()) < MAX_BODY_BYTES
    decision = client.post("/score", json={"events": sent}).json()
    assert decision["action"] == "block"


@needs_world
def test_the_seed_is_let_in_at_start_up_not_on_the_first_request(seed, tmp_path, monkeypatch):
    # Review finding 2: the first /score loaded every seed write before its moment (~800 ms).
    monkeypatch.delenv("KYA_STATE_AS_OF", raising=False)
    start = runs_start_ms(STATE_DIR / "world")
    assert start_moment(STATE_DIR, None) == start  # the default for the real world
    assert start_moment(STATE_DIR, seed) is None  # a test's own seed starts at the beginning
    monkeypatch.setenv("KYA_STATE_AS_OF", "2026-12-15")
    assert start_moment(STATE_DIR, None) == start + 44 * 24 * HOUR_MS  # midnight, India time
    monkeypatch.setenv("KYA_STATE_AS_OF", str(start + 5))
    assert start_moment(STATE_DIR, None) == start + 5
    app = create_app(STATE_DIR, journal=tmp_path / "j.jsonl", seed=seed, as_of_ms=start)
    store = app.state.store
    assert all(at >= start for at, _, _ in store._pending)  # everything before it already in


@needs_world
def test_a_late_observation_cannot_reach_back_before_a_decision(seed, tmp_path):
    # Review finding 3: a visit observed after a later payment was decided was journalled at its
    # own end, so a replay of that later decision saw it and the live one hadn't.
    journal, audit = tmp_path / "journal.jsonl", tmp_path / "audit.jsonl"
    app = TestClient(create_app(STATE_DIR, journal=journal, seed=seed, audit=audit))
    early = shifted(golden_log("G05"), 0, principal="C1001")
    early = [e for e in early if e["event_type"] != "payment_outcome"]
    later = shifted(early, 3 * HOUR_MS)
    assert app.post("/score", json={"events": later}).status_code == 200
    decided = [e for e in later if e["event_type"] == "transaction"][-1]["timestamp_ms"]
    # Only now does the bank send the earlier visit (abandoned without logging out, say).
    assert app.post("/observe", json={"events": early}).json()["writes"] > 0
    assert {w.effective_ms for w in read_journal(journal)} == {decided}
    # After a restart the guard still holds: the audit log says what was decided.
    restarted = create_app(STATE_DIR, journal=journal, seed=seed, audit=audit)
    assert restarted.state.store.served_ms == decided


@needs_world
def test_observe_refuses_a_far_future_time_and_keeps_the_store_usable(client):
    # Review finding 7: one event in the year 31 million moved the store past every real moment.
    visit = shifted(golden_log("G05"), 0, principal="C1001")
    future = [*visit, {**visit[-1], "event_id": "e999", "timestamp_ms": 10**18}]
    assert client.post("/observe", json={"events": future}).status_code == 400
    assert client.post("/score", json={"events": visit}).status_code == 200


@needs_world
def test_a_torn_last_journal_line_does_not_stop_the_service(seed, tmp_path):
    # Review finding 7: a crash in the middle of a journal line made every restart fail.
    journal = tmp_path / "journal.jsonl"
    app = TestClient(create_app(STATE_DIR, journal=journal, seed=seed, audit=tmp_path / "a"))
    visit = shifted(golden_log("G05"), 0, principal="C1001")
    written = app.post("/observe", json={"events": visit}).json()["writes"]
    whole = journal.read_bytes()
    journal.write_bytes(whole + whole.split(b"\n")[0][:40])  # half of one more line
    restarted = create_app(STATE_DIR, journal=journal, seed=seed, audit=tmp_path / "a")
    assert len(read_journal(journal)) == written
    assert journal.read_bytes() == whole  # the torn part is cut off, so appends start clean
    assert restarted.state.store.latest_ms is not None


@needs_world
@pytest.mark.parametrize("mandate", [5, True, "a mandate", [1, 2]])
def test_a_mandate_that_is_not_an_object_is_blocked_not_a_503(client, mandate):
    # Review finding 8: several lanes raised, fewer than 3 reasons were left, and block became 503.
    log = golden_log("G02")
    tx = [e for e in log if e["event_type"] == "transaction"][-1]
    tx["agent_mandate"] = mandate
    decision = client.post("/score", json={"events": log}).json()
    assert decision["action"] == "block"
    assert "MANDATE_MALFORMED" in codes(decision)


@needs_world
def test_a_log_of_only_payment_outcomes_is_unreadable_not_a_crash(client):
    # Review finding 8: decision_time raised IndexError (500).
    outcome = [e for e in golden_log("G04") if e["event_type"] == "payment_outcome"]
    assert client.post("/score", json={"events": outcome}).status_code == 400
