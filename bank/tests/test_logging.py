"""Tests for session lifecycle, privacy enforcement, decision step, and JSONL logs (B1–B5)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from bank.app.logger import DEFAULT_LOG_DIR, now_ms
from bank.app.main import create_app
from bank.app.routes import LOG_COOKIE
from bank.app.store import seed_store
from bank.stepup.stepup import ask_scorer
from common.contracts import read_log, session_problems, to_base


def test_one_log_per_visit_across_failed_logins_and_logout(tmp_path: Path) -> None:
    app = create_app(store=seed_store(), log_dir=tmp_path)
    client = TestClient(app)

    assert client.get("/login").status_code == 200
    sid = client.cookies.get(LOG_COOKIE)
    assert sid is not None and sid.startswith("S-")

    # Two failed logins, then a successful login, then 3 balance reads -> ONE log file.
    assert client.post("/login", data={"username": "aarav", "password": "bad1"}).status_code == 401
    assert client.post("/login", data={"username": "aarav", "password": "bad2"}).status_code == 401
    assert (
        client.post(
            "/login", data={"username": "aarav", "password": "demo123"}, follow_redirects=False
        ).status_code
        == 303
    )
    assert client.cookies.get(LOG_COOKIE) == sid

    for _ in range(3):
        assert client.get("/").status_code == 200

    # Logout ends the visit and displays the session_id.
    logout = client.post("/logout")
    assert logout.status_code == 200
    assert sid in logout.text

    log_file = tmp_path / f"{sid}.jsonl"
    events = read_log(log_file)
    assert session_problems(events, tier="extended") == []
    assert session_problems(to_base(events), tier="base") == []
    assert {e["session_id"] for e in events} == {sid}

    # Next request starts a new visit.
    assert client.get("/login").status_code == 200
    next_sid = client.cookies.get(LOG_COOKIE)
    assert next_sid is not None and next_sid != sid


def test_signup_keeps_one_visit_log(tmp_path: Path) -> None:
    app = create_app(store=seed_store(), log_dir=tmp_path)
    client = TestClient(app)

    assert client.get("/signup").status_code == 200
    sid = client.cookies.get(LOG_COOKIE)
    assert (
        client.post(
            "/signup",
            data={"username": "neha.k", "display_name": "Neha K", "password": "pass123"},
            follow_redirects=False,
        ).status_code
        == 303
    )
    assert client.get("/").status_code == 200
    assert client.cookies.get(LOG_COOKIE) == sid
    events = read_log(tmp_path / f"{sid}.jsonl")
    assert session_problems(events, tier="extended") == []


def test_new_payee_true_even_for_saved_unpaid_payee_then_false(tmp_path: Path) -> None:
    app = create_app(store=seed_store(), log_dir=tmp_path)
    client = TestClient(app)
    client.post("/login", data={"username": "aarav", "password": "demo123"})
    sid = client.cookies.get(LOG_COOKIE)

    # Save a new payee without paying them yet.
    assert (
        client.post(
            "/payees",
            data={
                "display_name": "Rohan Verma",
                "rail": "upi",
                "identifier": "rohan.verma@okfake",
                "ifsc": "",
            },
        ).status_code
        == 200
    )

    # First payment to saved-but-never-paid payee -> new_payee=True.
    assert (
        client.post(
            "/transfer",
            data={
                "rail": "upi",
                "saved_payee_id": "upi:rohan.verma@okfake",
                "amount_inr": "100",
                "note": "First",
            },
        ).status_code
        == 200
    )
    # Second payment -> new_payee=False.
    assert (
        client.post(
            "/transfer",
            data={
                "rail": "upi",
                "saved_payee_id": "upi:rohan.verma@okfake",
                "amount_inr": "100",
                "note": "Second",
            },
        ).status_code
        == 200
    )

    events = read_log(tmp_path / f"{sid}.jsonl")
    tx_events = [e for e in events if e["event_type"] == "transaction"]
    assert len(tx_events) == 2
    assert tx_events[0]["transaction"]["new_payee"] is True
    assert tx_events[1]["transaction"]["new_payee"] is False
    outcomes = [e for e in events if e["event_type"] == "payment_outcome"]
    assert len(outcomes) == 2
    assert all(
        o["payment_outcome"]["decided_action"] == "allow"
        and o["payment_outcome"]["status"] == "executed"
        for o in outcomes
    )


def test_server_privacy_and_input_validation(tmp_path: Path) -> None:
    app = create_app(store=seed_store(), log_dir=tmp_path)
    client = TestClient(app)
    client.post("/login", data={"username": "aarav", "password": "demo123"})
    sid = client.cookies.get(LOG_COOKIE)
    ts = now_ms()

    # Password value must be dropped server-side.
    res = client.post(
        "/events",
        json={
            "events": [
                {
                    "event_type": "input_change",
                    "timestamp_ms": ts,
                    "page": "/login",
                    "element_id": "login-password",
                    "input_change": {"source": "typed", "length": 7, "value": "demo123"},
                },
                {
                    "event_type": "keystroke",
                    "timestamp_ms": ts + 1,
                    "page": "/login",
                    "element_id": "login-password",
                    "keystroke": {
                        "dwell_ms": 55,
                        "flight_ms": None,
                        "backspace": False,
                        "key": "d",
                    },
                },
            ]
        },
    )
    assert res.status_code == 200

    # Bad timestamps rejected with 400.
    assert (
        client.post(
            "/events",
            json={
                "events": [
                    {"event_type": "click", "timestamp_ms": "abc", "click": {"x": 1, "y": 1}}
                ]
            },
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/events",
            json={
                "events": [{"event_type": "click", "timestamp_ms": 1, "click": {"x": 1, "y": 1}}]
            },
        ).status_code
        == 400
    )

    # Bad payee_id and sub-paise amount rejected with 400.
    assert (
        client.post(
            "/transfer",
            data={
                "rail": "upi",
                "manual_identifier": "bad id@okfake",
                "amount_inr": "100",
            },
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/transfer",
            data={
                "rail": "upi",
                "manual_identifier": "rohan.verma@okfake",
                "amount_inr": "0.001",
            },
        ).status_code
        == 400
    )

    events = read_log(tmp_path / f"{sid}.jsonl")
    assert session_problems(events, tier="extended") == []
    ic = [e for e in events if e["event_type"] == "input_change"][0]
    assert ic["input_change"]["value"] is None
    ks = [e for e in events if e["event_type"] == "keystroke"][0]
    assert "key" not in ks["keystroke"]


def test_decision_actions_and_scorer_fail_safe(tmp_path: Path, monkeypatch) -> None:
    app = create_app(store=seed_store(), log_dir=tmp_path)
    client = TestClient(app)
    client.post("/login", data={"username": "aarav", "password": "demo123"})
    sid = client.cookies.get(LOG_COOKIE)

    # 1. hold -> pending
    monkeypatch.setattr("bank.app.routes.ask_scorer", lambda *_a, **_kw: {"action": "hold"})
    hold_res = client.post(
        "/transfer",
        data={"rail": "upi", "manual_identifier": "rohan.verma@okfake", "amount_inr": "200"},
    )
    assert hold_res.status_code == 200
    assert "on hold" in hold_res.text

    # 2. block -> declined (403)
    monkeypatch.setattr("bank.app.routes.ask_scorer", lambda *_a, **_kw: {"action": "block"})
    block_res = client.post(
        "/transfer",
        data={"rail": "upi", "manual_identifier": "rohan.verma@okfake", "amount_inr": "200"},
    )
    assert block_res.status_code == 403
    assert "declined" in block_res.text

    # 3. step_up -> confirmation page -> approve -> executed
    monkeypatch.setattr("bank.app.routes.ask_scorer", lambda *_a, **_kw: {"action": "step_up"})
    su_res = client.post(
        "/transfer",
        data={"rail": "upi", "manual_identifier": "rohan.verma@okfake", "amount_inr": "200"},
    )
    assert su_res.status_code == 200
    assert "Additional Confirmation Required" in su_res.text
    stepup_id = next(iter(app.state.store.pending_stepups))
    done_res = client.post(f"/stepup/{stepup_id}", data={"decision": "approve"})
    assert done_res.status_code == 200
    assert "Paid ₹200.00" in done_res.text

    # 4. Unreachable scorer fails safe to step_up
    down = ask_scorer([], scorer_url="http://127.0.0.1:1")
    assert down["action"] == "step_up"

    events = read_log(tmp_path / f"{sid}.jsonl")
    assert session_problems(events, tier="extended") == []
    outcomes = [e["payment_outcome"] for e in events if e["event_type"] == "payment_outcome"]
    assert [(o["decided_action"], o["status"]) for o in outcomes] == [
        ("hold", "pending"),
        ("block", "declined"),
        ("step_up", "executed"),
    ]


def test_the_log_folder_can_be_moved_away_from_the_real_dataset(
    tmp_path: Path, monkeypatch
) -> None:
    # Tests (and anyone experimenting) set KYA_LOG_DIR so their sessions never mix into data/raw/.
    monkeypatch.setenv("KYA_LOG_DIR", str(tmp_path))
    assert create_app(store=seed_store()).state.logger.log_dir == tmp_path
    monkeypatch.delenv("KYA_LOG_DIR")
    assert create_app(store=seed_store()).state.logger.log_dir == DEFAULT_LOG_DIR
