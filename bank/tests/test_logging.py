"""Tests for browser telemetry ingestion and server-side JSONL logging (PLAN 1.5–1.6)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from bank.app.main import create_app
from bank.app.routes import LOG_COOKIE
from bank.app.store import seed_store
from common.contracts import read_log, session_problems, to_base


def test_full_session_writes_valid_jsonl_for_extended_and_base(tmp_path: Path) -> None:
    app = create_app(store=seed_store(), log_dir=tmp_path)
    client = TestClient(app)

    # Static telemetry script and clock sync endpoint
    assert client.get("/telemetry/telemetry.js").status_code == 200
    time_res = client.get("/api/time")
    assert time_res.status_code == 200
    server_ms = time_res.json()["server_time_ms"]

    # Login starts a fresh log session for cust_001
    login = client.post(
        "/login",
        data={"username": "aarav", "password": "demo123"},
        follow_redirects=False,
    )
    assert login.status_code == 303
    sid = client.cookies.get(LOG_COOKIE)
    assert sid is not None and sid.startswith("S-")

    # Visit pages & perform flows
    assert client.get("/").status_code == 200
    assert client.get("/shop").status_code == 200
    assert (
        client.post(
            "/bills/fetch", data={"biller_id": "bescom", "consumer_number": "900112233"}
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/bills/pay", data={"biller_id": "bescom", "consumer_number": "900112233"}
        ).status_code
        == 200
    )
    assert client.get("/requests").status_code == 200
    assert client.post("/support", data={"message": "Check my bill"}).status_code == 200
    assert (
        client.post(
            "/transfer",
            data={
                "rail": "upi",
                "saved_payee_id": "",
                "manual_identifier": "rohan.verma@okbank",
                "manual_ifsc": "",
                "manual_name": "",
                "amount_inr": "250",
                "note": "Dinner",
            },
        ).status_code
        == 200
    )

    # Simulate browser telemetry batch via POST /events
    batch = [
        {
            "event_type": "page_view",
            "timestamp_ms": server_ms + 1,
            "page": "/transfer",
            "device": {
                "os": "Win32",
                "screen_width": 1920,
                "screen_height": 1080,
                "input_method": "mouse",
                "device_hash": "dh_abcd1234",
            },
            "client": {
                "user_agent": "Mozilla/5.0",
                "browser": "Chrome",
                "language": "en-IN",
                "timezone": "Asia/Kolkata",
                "viewport_width": 1280,
                "viewport_height": 720,
                "automation_flag": False,
            },
            "page_view": {"referrer_origin": None, "prefill": []},
        },
        {
            "event_type": "mouse_move",
            "timestamp_ms": server_ms + 2,
            "page": "/transfer",
            "mouse_move": {
                "points": [{"dt_ms": i * 16, "x": 100 + i, "y": 200} for i in range(250)]
            },
        },
        {
            "event_type": "scroll",
            "timestamp_ms": server_ms + 3,
            "page": "/transfer",
            "scroll": {"dx": 0, "dy": 120, "viewport_top": 120, "viewport_height": 720},
        },
        {
            "event_type": "click",
            "timestamp_ms": server_ms + 4,
            "page": "/transfer",
            "element_id": "transfer-manual-identifier",
            "click": {
                "x": 300,
                "y": 250,
                "button": "left",
                "target": {"x": 200, "y": 230, "width": 320, "height": 36},
            },
        },
        {
            "event_type": "keystroke",
            "timestamp_ms": server_ms + 5,
            "page": "/transfer",
            "element_id": "transfer-manual-identifier",
            "keystroke": {"dwell_ms": 80, "flight_ms": None, "backspace": False, "key": "r"},
        },
        {
            "event_type": "input_change",
            "timestamp_ms": server_ms + 6,
            "page": "/transfer",
            "element_id": "transfer-manual-identifier",
            "input_change": {
                "source": "typed",
                "length": 19,
                "value": "rohan.verma@okbank",
            },
        },
        {
            "event_type": "form_submit",
            "timestamp_ms": server_ms + 7,
            "page": "/transfer",
            "element_id": "transfer-form",
        },
    ]
    ev_res = client.post("/events", json={"events": batch})
    assert ev_res.status_code == 200
    assert ev_res.json()["count"] == len(batch)

    log_file = tmp_path / f"{sid}.jsonl"
    assert log_file.exists()

    events = read_log(log_file)
    assert session_problems(events, tier="extended") == []
    assert session_problems(to_base(events), tier="base") == []

    types = {e["event_type"] for e in events}
    assert {
        "api_call",
        "page_view",
        "content_view",
        "bill_fetch",
        "transaction",
        "mouse_move",
        "scroll",
        "click",
        "keystroke",
        "input_change",
        "form_submit",
    }.issubset(types)

    # Privacy & cap checks
    mouse_events = [e for e in events if e["event_type"] == "mouse_move"]
    assert len(mouse_events[0]["mouse_move"]["points"]) == 200
    ks_events = [e for e in events if e["event_type"] == "keystroke"]
    assert "key" not in ks_events[0]["keystroke"]
