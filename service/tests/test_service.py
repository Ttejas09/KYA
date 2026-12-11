"""The scorer service over HTTP, on the goldens and the real world files (data/state/)."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from common.contracts import decision_problems
from service.app import ROOT, world_state

GOLDEN = ROOT / "contracts" / "golden"
STATE_DIR = ROOT / "data" / "state"


def golden_log(prefix: str) -> list[dict]:
    folder = next(GOLDEN.glob(f"{prefix}*"))
    return json.loads((folder / "log.json").read_text("utf-8"))


@pytest.fixture(scope="module")
def client():
    from service.app import create_app

    return TestClient(create_app(STATE_DIR), raise_server_exceptions=False)


def test_a_payment_outside_the_mandate_is_blocked_and_the_decision_keeps_the_contract(client):
    response = client.post("/score", json={"events": golden_log("G04")})
    assert response.status_code == 200
    decision = response.json()
    assert decision_problems(decision) == []
    assert decision["action"] == "block"


def test_a_session_older_than_the_state_is_refused_so_it_never_sees_its_future(client):
    log = golden_log("G04")
    _, as_of = world_state(STATE_DIR)
    shift = max(e["timestamp_ms"] for e in log) - as_of
    old = [{**e, "timestamp_ms": e["timestamp_ms"] - shift} for e in log]  # decided at as_of
    assert client.post("/score", json={"events": old}).status_code == 409


def test_errors_are_http_errors_never_decisions(client):
    assert client.post("/score", content=b"not json").status_code == 400
    assert client.post("/score", json={"log": []}).status_code == 400
    assert client.post("/score", content=b"x" * (3 * 1024 * 1024)).status_code == 413
    # a bot-only visit has fewer than 3 honest reasons until the actor lane exists
    assert client.post("/score", json={"events": golden_log("G08")}).status_code == 503


def test_observe_says_the_store_is_not_built(client):
    assert client.post("/observe", json={"events": []}).json()["observed"] is False


def test_the_state_holds_only_what_was_true_before_its_own_moment():
    state, as_of = world_state(STATE_DIR)
    world = json.loads((STATE_DIR / "world" / "customers.json").read_text("utf-8"))
    assert len(state["customers"]) == len(world) == 300
    assert all(p["account_opened_ms"] < as_of for p in state["payees"].values())
    for c in world:
        mine = state["customers"][c["principal_id"]]
        late = {p["payee_id"] for p in c["payees"] if p["added_at"] >= as_of}
        assert not late & mine["saved_payees"]
        live = [
            d["key"]["x"]
            for d in c["devices"]
            if d["added_at"] < as_of and not (d["revoked_at"] and d["revoked_at"] < as_of)
        ]
        assert mine["device_keys"] == live  # a phone retired before the moment signs nothing
    assert "devices" not in next(iter(state["customers"].values()))  # unknown, never "new"


def test_a_late_event_cannot_lift_an_older_payment_past_the_snapshot(client):
    log = golden_log("G04")
    _, as_of = world_state(STATE_DIR)
    shift = max(e["timestamp_ms"] for e in log) - (as_of - 3_600_000)  # paid an hour before
    old = [{**e, "timestamp_ms": e["timestamp_ms"] - shift} for e in log]
    late = {**old[-1], "event_id": "e999", "timestamp_ms": as_of + 1}
    assert client.post("/score", json={"events": [*old, late]}).status_code == 409
