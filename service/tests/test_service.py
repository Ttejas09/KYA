"""The scorer service over HTTP, on the goldens and the real world files (data/state/).

How these tests work: the half-million seed writes are made once (the `seed` fixture in
conftest.py), and each test starts its own service from them with a fresh journal and audit log in
a temporary folder, so tests never depend on each other's order (a store only moves forward in
time) and never touch data/state/.
"""

from __future__ import annotations

import copy
import json

import pytest
from fastapi.testclient import TestClient

import service.app as service_app
from common.contracts import decision_problems
from service.app import ROOT, create_app

GOLDEN = ROOT / "contracts" / "golden"
STATE_DIR = ROOT / "data" / "state"
HOUR_MS = 3_600_000
needs_world = pytest.mark.skipif(
    not (STATE_DIR / "world" / "history.jsonl").exists(), reason="python kya.py world write"
)


def golden_log(prefix: str) -> list[dict]:
    folder = next(GOLDEN.glob(f"{prefix}*"))
    return json.loads((folder / "log.json").read_text("utf-8"))


def shifted(log: list[dict], ms: int, principal: str | None = None) -> list[dict]:
    """The same visit `ms` later, optionally for another customer."""
    out = copy.deepcopy(log)
    for e in out:
        e["timestamp_ms"] += ms
        if principal and e.get("principal_id"):
            e["principal_id"] = principal
    return out


def codes(decision: dict) -> set[str]:
    return {i["code"] for i in decision["details"]["evidence"]}


@needs_world
def test_a_payment_outside_the_mandate_is_blocked_and_the_decision_keeps_the_contract(client):
    response = client.post("/score", json={"events": golden_log("G04")})
    assert response.status_code == 200
    decision = response.json()
    assert decision_problems(decision) == []
    assert decision["action"] == "block"


@needs_world
def test_once_the_store_has_moved_past_a_moment_that_moment_is_refused(client):
    later = golden_log("G05")
    earlier = golden_log("G04")  # decided three days before G05
    assert client.post("/score", json={"events": later}).status_code == 200
    # Deciding G05 let in the world's history up to its moment, so G04's moment is past.
    assert client.post("/score", json={"events": earlier}).status_code == 409


@needs_world
def test_a_late_event_does_not_move_an_old_payment_past_the_refusal(client):
    assert client.post("/score", json={"events": golden_log("G05")}).status_code == 200
    old = golden_log("G04")
    late = {**old[0], "event_id": "e999", "timestamp_ms": 1_794_721_900_000}  # after G05
    assert client.post("/score", json={"events": [*old, late]}).status_code == 409


@needs_world
def test_errors_are_http_errors_never_decisions(client):
    assert client.post("/score", content=b"not json").status_code == 400
    assert client.post("/score", json={"log": []}).status_code == 400
    assert client.post("/score", json={"events": []}).status_code == 400
    assert client.post("/score", content=b"x" * (3 * 1024 * 1024)).status_code == 413
    # a bot-only visit is decided now the actor lane exists (model A, PLAN 2.8) ...
    assert client.post("/score", json={"events": golden_log("G08")}).status_code == 200


@needs_world
def test_a_decision_the_engine_cant_explain_is_a_503_never_a_decision(client, monkeypatch):
    # ... and a decision with fewer than 3 honest reasons is still refused, never invented.
    def no_reasons(*_args, **_kwargs):
        raise ValueError("fewer than 3 reasons for this decision")

    monkeypatch.setattr(service_app, "score_with_timings", no_reasons)
    assert client.post("/score", json={"events": golden_log("G08")}).status_code == 503


@needs_world
def test_an_observed_visit_is_known_to_the_next_decision_and_survives_a_restart(seed, tmp_path):
    journal, audit = tmp_path / "journal.jsonl", tmp_path / "audit.jsonl"
    app = TestClient(create_app(STATE_DIR, journal=journal, seed=seed, audit=audit))
    # G05's transfer, made by world customer C1001 instead: a payee C1001 never paid.
    visit = shifted(golden_log("G05"), 0, principal="C1001")
    # The golden ends with its own step-up outcome (pending); here the bank lets it through.
    visit = [e for e in visit if e["event_type"] != "payment_outcome"]
    first = app.post("/score", json={"events": visit}).json()
    assert "FIRST_TIME_PAYEE" in codes(first)

    # The bank lets it through and sends the finished visit to /observe.
    pay = [e for e in visit if e["event_type"] == "transaction"][-1]
    outcome = {
        **{k: pay[k] for k in ("session_id", "principal_id")},
        "event_id": "e900",
        "timestamp_ms": pay["timestamp_ms"] + 10,
        "event_type": "payment_outcome",
        "payment_outcome": {
            "transaction_event_id": pay["event_id"],
            "decided_action": "allow",
            "status": "executed",
        },
    }
    observed = app.post("/observe", json={"events": [*visit, outcome]}).json()
    assert observed["observed"] is True and observed["writes"] > 0
    assert journal.read_text("utf-8").count("\n") == observed["writes"]

    # Two hours later, paying the same payee again: it is now a payee paid before.
    again = shifted(visit, 2 * HOUR_MS)
    second = app.post("/score", json={"events": again}).json()
    assert "FIRST_TIME_PAYEE" not in codes(second) and "PAYEE_PAID_BEFORE" in codes(second)

    # A restart replays the journal: the same knowledge, and the past stays closed.
    restarted = TestClient(create_app(STATE_DIR, journal=journal, seed=seed, audit=audit))
    assert restarted.post("/score", json={"events": visit}).status_code == 409
    assert "PAYEE_PAID_BEFORE" in codes(restarted.post("/score", json={"events": again}).json())


@needs_world
def test_a_visit_with_no_customer_signed_in_changes_nothing(client):
    login = [{**golden_log("G08")[0], "principal_id": None}]
    assert client.post("/observe", json={"events": login}).json() == {"observed": True, "writes": 0}
    assert client.post("/observe", content=b"[]").status_code == 400


@needs_world
def test_every_decision_leaves_an_audit_line_that_replays(seed, tmp_path):
    from engine.score import replay_problems

    audit = tmp_path / "audit.jsonl"
    app = create_app(STATE_DIR, journal=tmp_path / "journal.jsonl", seed=seed, audit=audit)
    log = golden_log("G04")
    decision = TestClient(app).post("/score", json={"events": log}).json()
    (record,) = [json.loads(line) for line in audit.read_text("utf-8").splitlines()]
    assert record["input_sha256"] == decision["details"]["input_sha256"]
    assert record["action"] == decision["action"] and record["session_id"] == log[0]["session_id"]
    # A replay rebuilds the store from the same seed and journal, as of the same moment.
    fresh = create_app(STATE_DIR, journal=tmp_path / "journal.jsonl", seed=seed)
    view = fresh.state.store.view(record["decided_at_ms"])
    assert replay_problems(record, log, view) == []


@needs_world
def test_an_unreadable_log_is_refused(client):
    log = golden_log("G04")
    log[3]["timestamp_ms"] = "soon"
    assert client.post("/score", json={"events": log}).status_code == 400


@needs_world
def test_observe_counts_the_payment_on_its_mandate(seed, tmp_path):
    # Item 6 (PLAN 2.9): the counter updater runs beside the profile updater, journalled first.
    journal = tmp_path / "journal.jsonl"
    app = TestClient(create_app(STATE_DIR, journal=journal, seed=seed, audit=tmp_path / "a"))
    visit = golden_log("G02")
    for e in visit:
        if e["event_type"] == "payment_outcome":
            e["payment_outcome"].update(decided_action="allow", status="executed")
    assert app.post("/observe", json={"events": visit}).status_code == 200
    items = [json.loads(line)["item"] for line in journal.read_text("utf-8").split("\n") if line]
    # One more payment today, ₹1,840 this month, and the payment noted as counted (1.14.0).
    assert items.count("mandate_counters") == 3


@needs_world
def test_agent_challenge_two_calls_succeed_without_409_or_double_counting(
    seed, tmp_path, monkeypatch
):
    import importlib

    from common.ed25519 import public_jwk, sign_mandate, synthetic_key
    from engine.actor_model import CLASS_CODES, ActorEstimate
    from engine.evidence import item

    app = TestClient(
        create_app(STATE_DIR, journal=tmp_path / "j.jsonl", seed=seed, audit=tmp_path / "a.jsonl")
    )
    # Shift G02 to open a payment with a daily limit of 1 and broad payees (borderline).
    log = shifted(golden_log("G02"), 0, principal="C1001")
    log = [e for e in log if e["event_type"] != "payment_outcome"]
    tx = [e for e in log if e["event_type"] == "transaction"][-1]
    key = synthetic_key("principal C1001")
    doc = {
        "mandate_id": "M-TWO-CALL",
        "version": 1,
        "principal_id": "C1001",
        "principal_key_id": public_jwk(key)["kid"],
        "agent_id": tx["agent_id"],
        "agent_key_thumbprint": tx["agent_mandate"]["agent_key_thumbprint"],
        "purpose_code": "transfer",
        "purpose_text": "Helper transfer",
        "permitted_actions": ["transfer"],
        "currency": "INR",
        "max_amount_per_txn": 5_000,
        "max_total_per_period": 10_000,
        "period": "month",
        "max_txn_per_day": 1,
        "allowed_merchant_categories": [],
        "allowed_payees": [],
        "issued_at": tx["timestamp_ms"] - 60_000,
        "valid_from": tx["timestamp_ms"] - 60_000,
        "expires_at": tx["timestamp_ms"] + 86_400_000,
        "nonce": "nonce-twocall-0001",
    }
    tx["agent_mandate"] = sign_mandate(doc, key)
    tx["transaction"].update(
        action="transfer",
        amount=600.0,
        payee_id="upi:fresh@okfake",
        new_payee=True,
        merchant_category=None,
        rail="upi",
        payee_type="person",
    )

    monkeypatch.setattr(
        importlib.import_module("engine.score"),
        "actor_estimate",
        lambda ev: ActorEstimate(
            {c: 0.94 if c == "llm_agent" else 0.03 for c in CLASS_CODES},
            "llm_agent",
            [item(CLASS_CODES["llm_agent"], [ev[-1]["event_id"]], signal="test")],
        ),
    )

    first = app.post("/score", json={"events": log})
    assert first.status_code == 200
    d1 = first.json()
    chal = d1["details"]["agent_challenge"]
    assert d1["action"] == "step_up" and chal is not None

    extended = [
        *log,
        {
            "session_id": tx["session_id"],
            "event_id": "e901",
            "timestamp_ms": tx["timestamp_ms"] + 5,
            "event_type": "agent_challenge",
            "agent_challenge": {
                "challenge_id": chal["challenge_id"],
                "question": "payee_source",
                "payee_id": chal["payee_id"],
            },
        },
        {
            "session_id": tx["session_id"],
            "event_id": "e902",
            "timestamp_ms": tx["timestamp_ms"] + 50,
            "event_type": "agent_reply",
            "agent_reply": {"challenge_id": chal["challenge_id"], "claimed_source": "none"},
        },
    ]
    second = app.post("/score", json={"events": extended})
    assert second.status_code == 200
    d2 = second.json()
    assert "MANDATE_DAILY_COUNT_EXCEEDED" not in codes(d2)
    assert "AGENT_CHALLENGE_NO_VALID_SOURCE" in codes(d2)
    assert d2["details"]["agent_challenge"] is None


@needs_world
def test_demo_mode_writes_the_console_feed_with_a_trust_line_ending_at_the_decision(seed, tmp_path):
    feed = tmp_path / "feed.jsonl"
    app = create_app(
        STATE_DIR, journal=tmp_path / "j.jsonl", seed=seed, audit=tmp_path / "a.jsonl",
        console_feed=feed,
    )  # fmt: skip
    decision = TestClient(app).post("/score", json={"events": golden_log("G04")}).json()
    record = json.loads(feed.read_text("utf-8").splitlines()[-1])
    assert record["decision"]["action"] == decision["action"] == "block"
    line = record["trust_line"]
    assert len(line) >= 3
    assert line[-1]["score"] == decision["agent_trust_score"]  # same view, same answer
    assert [p["t_s"] for p in line] == sorted(p["t_s"] for p in line)
