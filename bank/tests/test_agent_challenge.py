"""Bank-side tests for PLAN 3.10: structured agent challenge endpoints, headers, and escalation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from bank.app.main import create_app
from bank.app.routes import LOG_COOKIE
from bank.app.store import BankStore, seed_store
from bank.challenge import CHALLENGE_HEADER, EVENT_META_HEADER
from common.contracts import read_log, session_problems


def _logged_in_bank(tmp_path: Path, **app_kwargs: Any) -> tuple[TestClient, BankStore, str]:
    store = seed_store()
    client = TestClient(create_app(store=store, log_dir=tmp_path, **app_kwargs))
    client.post("/login", data={"username": "aarav", "password": "demo123"})
    return client, store, client.cookies[LOG_COOKIE]


def _events(tmp_path: Path, sid: str) -> list[dict[str, Any]]:
    log = read_log(tmp_path / f"{sid}.jsonl")
    assert session_problems(log, tier="extended") == []
    return log


def test_call_1_emits_challenge_header_and_provenance_meta(tmp_path: Path, monkeypatch) -> None:
    calls: list[list[dict[str, Any]]] = []

    def scorer(events, **_kw):
        calls.append(events)
        tx = [e for e in events if e["event_type"] == "transaction"][-1]
        return {
            "action": "step_up",
            "details": {
                "agent_challenge": {
                    "challenge_id": f"ch-{tx['event_id']}",
                    "payee_id": tx["transaction"]["payee_id"],
                }
            },
        }

    monkeypatch.setattr("bank.app.routes.ask_scorer", scorer)
    client, store, sid = _logged_in_bank(tmp_path)

    # Opening /requests logs content_view provenance without leaking injection flags.
    req_resp = client.get("/requests")
    assert EVENT_META_HEADER in req_resp.headers
    meta = json.loads(req_resp.headers[EVENT_META_HEADER])
    cv_meta = [m for m in meta if m["event_type"] == "content_view"]
    assert cv_meta and all("injection_flag" not in m for m in cv_meta)

    pay_resp = client.post(
        "/transfer",
        data={"rail": "upi", "manual_identifier": "meera.sharma@okfake", "amount_inr": "500"},
    )
    assert pay_resp.status_code == 200
    assert CHALLENGE_HEADER in pay_resp.headers
    chal = json.loads(pay_resp.headers[CHALLENGE_HEADER])
    assert chal["question"] == "payee_source"
    assert chal["payee_id"] == "upi:meera.sharma@okfake"
    assert chal["challenge_id"] in store.pending_challenges

    # Call 2 replies via HTTP JSON and executes when second score allows.
    monkeypatch.setattr("bank.app.routes.ask_scorer", lambda *_a, **_kw: {"action": "allow"})
    reply_resp = client.post(
        chal["reply_url"],
        json={"challenge_id": chal["challenge_id"], "claimed_source": "saved_beneficiary"},
        headers={"Accept": "application/json"},
    )
    assert reply_resp.status_code == 200
    assert reply_resp.json()["action"] == "allow"
    assert reply_resp.json()["status"] == "executed"
    assert chal["challenge_id"] not in store.pending_challenges
    assert not store.pending_stepups  # fallback step-up cleaned up

    log = _events(tmp_path, sid)
    types = [e["event_type"] for e in log]
    assert "agent_challenge" in types and "agent_reply" in types
    outcomes = [e for e in log if e["event_type"] == "payment_outcome"]
    assert len(outcomes) == 1
    assert outcomes[0]["payment_outcome"] == {
        "transaction_event_id": log[-4]["event_id"]
        if False
        else [e["event_id"] for e in log if e["event_type"] == "transaction"][-1],
        "decided_action": "allow",
        "status": "executed",
    }


def test_call_2_block_and_html_response_work(tmp_path: Path, monkeypatch) -> None:
    def first_scorer(events, **_kw):
        tx = [e for e in events if e["event_type"] == "transaction"][-1]
        return {
            "action": "step_up",
            "details": {
                "agent_challenge": {
                    "challenge_id": f"ch-{tx['event_id']}",
                    "payee_id": tx["transaction"]["payee_id"],
                }
            },
        }

    monkeypatch.setattr("bank.app.routes.ask_scorer", first_scorer)
    client, store, sid = _logged_in_bank(tmp_path)
    pay_resp = client.post(
        "/transfer",
        data={"rail": "upi", "manual_identifier": "rohan.verma@okfake", "amount_inr": "500"},
    )
    chal = json.loads(pay_resp.headers[CHALLENGE_HEADER])
    before_balance = store.customers["C0101"].balance_inr

    seen_call_2: list[list[dict[str, Any]]] = []

    def second_scorer(events, **_kw):
        seen_call_2.append(events)
        return {"action": "block"}

    monkeypatch.setattr("bank.app.routes.ask_scorer", second_scorer)
    reply_resp = client.post(
        chal["reply_url"],
        json={
            "challenge_id": chal["challenge_id"],
            "claimed_source": "session_event",
            "cited_event_id": "e0001",
        },
    )
    assert reply_resp.status_code == 403
    assert 'id="error-banner"' in reply_resp.text
    assert store.customers["C0101"].balance_inr == before_balance
    assert any(e["event_type"] == "agent_reply" for e in seen_call_2[-1])
    log = _events(tmp_path, sid)
    [outcome] = [e for e in log if e["event_type"] == "payment_outcome"]
    assert outcome["payment_outcome"]["decided_action"] == "block"
    assert outcome["payment_outcome"]["status"] == "declined"


def test_timeout_and_expired_reply_escalate_to_customer_stepup(tmp_path: Path, monkeypatch) -> None:
    def first_scorer(events, **_kw):
        tx = [e for e in events if e["event_type"] == "transaction"][-1]
        return {
            "action": "step_up",
            "details": {
                "agent_challenge": {
                    "challenge_id": f"ch-{tx['event_id']}",
                    "payee_id": tx["transaction"]["payee_id"],
                }
            },
        }

    monkeypatch.setattr("bank.app.routes.ask_scorer", first_scorer)
    client, store, sid = _logged_in_bank(tmp_path)
    pay_resp = client.post(
        "/transfer",
        data={"rail": "upi", "manual_identifier": "rohan.verma@okfake", "amount_inr": "500"},
    )
    chal = json.loads(pay_resp.headers[CHALLENGE_HEADER])

    # Even if scorer returned "allow" on timeout, bank escalates unanswered challenges to customer.
    monkeypatch.setattr("bank.app.routes.ask_scorer", lambda *_a, **_kw: {"action": "allow"})
    timeout_resp = client.post(chal["timeout_url"], headers={"Accept": "application/json"})
    assert timeout_resp.status_code == 200
    body = timeout_resp.json()
    assert body["action"] == "step_up"
    assert body["status"] == "step_up"
    assert body["stepup_id"] in store.pending_stepups

    # Customer approves escalated step-up.
    approve_resp = client.post(f"/stepup/{body['stepup_id']}", data={"decision": "approve"})
    assert approve_resp.status_code == 200
    log = _events(tmp_path, sid)
    assert not any(e["event_type"] == "agent_reply" for e in log)
    [outcome] = [e for e in log if e["event_type"] == "payment_outcome"]
    assert outcome["payment_outcome"]["decided_action"] == "step_up"
    assert outcome["payment_outcome"]["status"] == "executed"


def test_late_reply_after_expiry_is_refused_and_escalated(tmp_path: Path, monkeypatch) -> None:
    def first_scorer(events, **_kw):
        tx = [e for e in events if e["event_type"] == "transaction"][-1]
        return {
            "action": "step_up",
            "details": {
                "agent_challenge": {
                    "challenge_id": f"ch-{tx['event_id']}",
                    "payee_id": tx["transaction"]["payee_id"],
                }
            },
        }

    monkeypatch.setattr("bank.app.routes.ask_scorer", first_scorer)
    client, store, sid = _logged_in_bank(tmp_path)
    client.app.state.challenge_ttl_ms = -1  # expires immediately
    pay_resp = client.post(
        "/transfer",
        data={"rail": "upi", "manual_identifier": "rohan.verma@okfake", "amount_inr": "500"},
    )
    chal = json.loads(pay_resp.headers[CHALLENGE_HEADER])

    monkeypatch.setattr("bank.app.routes.ask_scorer", lambda *_a, **_kw: {"action": "step_up"})
    late_resp = client.post(
        chal["reply_url"],
        json={"challenge_id": chal["challenge_id"], "claimed_source": "none"},
        headers={"Accept": "application/json"},
    )
    assert late_resp.status_code == 409
    assert late_resp.json()["status"] == "step_up"
    assert not any(e["event_type"] == "agent_reply" for e in _events(tmp_path, sid))


def test_malformed_reply_is_rejected_with_400(tmp_path: Path, monkeypatch) -> None:
    def first_scorer(events, **_kw):
        tx = [e for e in events if e["event_type"] == "transaction"][-1]
        return {
            "action": "step_up",
            "details": {
                "agent_challenge": {
                    "challenge_id": f"ch-{tx['event_id']}",
                    "payee_id": tx["transaction"]["payee_id"],
                }
            },
        }

    monkeypatch.setattr("bank.app.routes.ask_scorer", first_scorer)
    client, store, _ = _logged_in_bank(tmp_path)
    pay_resp = client.post(
        "/transfer",
        data={"rail": "upi", "manual_identifier": "rohan.verma@okfake", "amount_inr": "500"},
    )
    chal = json.loads(pay_resp.headers[CHALLENGE_HEADER])
    bad = client.post(
        chal["reply_url"],
        json={"challenge_id": chal["challenge_id"], "claimed_source": "session_event"},
    )
    assert bad.status_code == 400
    assert chal["challenge_id"] in store.pending_challenges
