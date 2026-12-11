"""The bank as a run's stage (PLAN 2.1): a seed from the orchestrator, a simulated clock, and
its state handed back at the end through a door only the orchestrator can open.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from bank.app import clock
from bank.app.main import FINISH_PATH, create_app
from bank.app.routes import LOG_COOKIE
from bank.app.store import seed_store, state_as_seed
from common.agent_registry import AgentRegistry
from common.contracts import bank_seed_problems, read_log, session_problems
from common.ed25519 import public_jwk, synthetic_key
from common.web_bot_auth import sign_agent_request

DEMO_SEED = Path(__file__).resolve().parents[1] / "app" / "seed.json"
NOV_10 = 1_794_290_400_000  # 2026-11-10 11:30 India time
REVOKED_AT = 1_794_475_800_000  # 2026-11-12 15:00 India time, like A0113's revocation
TOKEN = "orchestrator-token-for-tests"
AGENT = synthetic_key("bank run test agent A0950")


def demo_seed(**changes: Any) -> dict[str, Any]:
    seed = json.loads(DEMO_SEED.read_text(encoding="utf-8"))
    seed.update(changes)
    return seed


def bank_from(tmp_path: Path, seed: dict[str, Any], **kwargs: Any) -> TestClient:
    tmp_path.mkdir(parents=True, exist_ok=True)
    path = tmp_path / "seed.json"
    path.write_text(json.dumps(seed), encoding="utf-8")
    return TestClient(create_app(store=seed_store(path), log_dir=tmp_path, **kwargs))


def visit_events(tmp_path: Path, client: TestClient) -> list[dict[str, Any]]:
    events = read_log(tmp_path / f"{client.cookies[LOG_COOKIE]}.jsonl")
    assert session_problems(events, tier="extended") == []
    return events


@pytest.fixture(autouse=True)
def real_clock_afterwards():
    yield
    clock.start_clock(None)  # other tests expect the real clock


def test_the_clock_starts_at_the_seed_moment_and_ticks_on(tmp_path: Path) -> None:
    client = bank_from(tmp_path, demo_seed(clock_start_ms=NOV_10))
    server_time = client.get("/api/time").json()["server_time_ms"]
    assert NOV_10 <= server_time < NOV_10 + 60_000  # telemetry.js sets its clock from this
    client.post("/login", data={"username": "aarav", "password": "demo123"})
    form = {"rail": "upi", "manual_identifier": "meera.sharma@okfake", "amount_inr": "500"}
    assert client.post("/transfer", data=form).status_code == 200
    events = visit_events(tmp_path, client)
    assert all(NOV_10 <= e["timestamp_ms"] < NOV_10 + 60_000 for e in events)
    state = client.app.state.store
    assert state.transactions[-1].timestamp_str.startswith("2026-11-10 11:3")


def test_a_revocation_shows_only_after_it_happened_on_the_simulated_clock(tmp_path: Path) -> None:
    card = {
        "card_version": 1,
        "agent_id": "A0950",
        "operator_id": "OP-950",
        "operator_name": "Synthetic Run Operator",
        "declared_framework": "browser-use",
        "keys": [public_jwk(AGENT)],
        "status": "revoked",
        "registered_at": NOV_10 - 86_400_000 * 100,
        "revoked_at": REVOKED_AT,
    }
    seen = {}
    for name, start in (("before", NOV_10), ("after", REVOKED_AT + 3_600_000)):
        client = bank_from(
            tmp_path / name, demo_seed(clock_start_ms=start), registry=AgentRegistry([card])
        )
        headers = sign_agent_request(
            "GET", "http://testserver/login", {}, b"", AGENT, created=start // 1000
        )
        client.get("/login", headers=headers)
        [identity] = [
            e for e in visit_events(tmp_path / name, client) if e["event_type"] == "agent_identity"
        ]
        seen[name] = identity["agent_identity"]
    assert seen["before"]["signature"] == "verified"
    assert seen["after"]["failure_reason"] == "revoked_key"


def test_state_round_trips_through_the_seed_format(tmp_path: Path) -> None:
    store = seed_store()
    first = state_as_seed(store)
    assert bank_seed_problems(first) == []
    path = tmp_path / "again.json"
    path.write_text(json.dumps(first), encoding="utf-8")
    assert state_as_seed(seed_store(path)) == first


def test_paid_payees_and_directory_come_from_the_seed(tmp_path: Path) -> None:
    seed = demo_seed(
        paid_payees_by_customer={"C0101": ["upi:old.friend@okfake"]},
        directory={"upi:old.friend@okfake": "Old Friend"},
    )
    client = bank_from(tmp_path, seed)
    client.post("/login", data={"username": "aarav", "password": "demo123"})
    form = {"rail": "upi", "manual_identifier": "old.friend@okfake", "amount_inr": "250"}
    assert client.post("/transfer", data=form).status_code == 200
    [payment] = [e for e in visit_events(tmp_path, client) if e["event_type"] == "transaction"]
    assert payment["transaction"]["new_payee"] is False  # paid before, though not listed
    assert client.app.state.store.transactions[-1].payee_name == "Old Friend"  # the lookup


def test_sign_ups_are_numbered_from_the_seeds_block(tmp_path: Path) -> None:
    """Contract 1.15.0. Every bank used to number sign-ups from its own count of customers, so
    every sign-up run (a bank with no customers) opened C0101, C0102...: 43 runs' accounts
    shared four ids. Each run's seed now says where its numbering starts."""
    seed = demo_seed(new_customer_numbers_from=136400)
    client = bank_from(tmp_path, seed)
    for name in ("vikram", "meera"):
        client.cookies.clear()  # each account in its own visit, as after a logout
        form = {"username": name, "display_name": name.title(), "password": "pass123"}
        assert client.post("/signup", data=form, follow_redirects=False).status_code == 303
    store = client.app.state.store
    assert store.find_customer_by_username("vikram").customer_id == "C136400"
    assert store.find_customer_by_username("meera").customer_id == "C136401"
    handed_back = state_as_seed(store)
    assert handed_back["new_customer_numbers_from"] == 136400
    assert bank_seed_problems(handed_back) == []


def test_a_numbering_block_outside_its_range_stops_the_bank(tmp_path: Path) -> None:
    """Below 100000 a block could reach the world's ids (C1001...) or the demo's (C0101...)."""
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(demo_seed(new_customer_numbers_from=1001)), encoding="utf-8")
    with pytest.raises(ValueError, match="breaks the contract"):
        seed_store(path)


def test_a_seed_that_breaks_the_contract_stops_the_bank(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(demo_seed(clock_start_ms="soon")), encoding="utf-8")
    with pytest.raises(ValueError, match="breaks the contract"):
        seed_store(path)


def test_the_seed_can_come_from_the_environment(tmp_path: Path, monkeypatch) -> None:
    path = tmp_path / "run.json"
    path.write_text(json.dumps(demo_seed(clock_start_ms=NOV_10)), encoding="utf-8")
    monkeypatch.setenv("KYA_BANK_SEED", str(path))
    assert seed_store().clock_start_ms == NOV_10


def test_finish_hands_back_the_state_and_ends_every_visit(tmp_path: Path) -> None:
    client = bank_from(tmp_path, demo_seed(clock_start_ms=NOV_10), control_token=TOKEN)
    client.post("/login", data={"username": "aarav", "password": "demo123"})
    form = {"rail": "upi", "manual_identifier": "meera.sharma@okfake", "amount_inr": "500"}
    client.post("/transfer", data=form)
    sid = client.cookies[LOG_COOKIE]
    lines_before = (tmp_path / f"{sid}.jsonl").read_text(encoding="utf-8")

    answer = client.post(FINISH_PATH, headers={"Authorization": f"Bearer {TOKEN}"})
    assert answer.status_code == 200
    state = answer.json()
    assert bank_seed_problems(state) == []
    assert state["transactions"][-1]["amount_inr"] == 500.0
    assert state["transactions"][-1]["timestamp_ms"] >= NOV_10
    assert sid not in client.app.state.logger.active_sessions()  # the visit was finalized
    # The door's own request is logged nowhere: the visit's log holds the same events.
    events = read_log(tmp_path / f"{sid}.jsonl")
    assert len(events) == len([line for line in lines_before.split("\n") if line.strip()])


@pytest.mark.parametrize(
    "token, headers",
    [
        (None, {"Authorization": f"Bearer {TOKEN}"}),  # no token set: no door at all
        (TOKEN, {}),
        (TOKEN, {"Authorization": "Bearer wrong"}),
        (TOKEN, {"Authorization": TOKEN}),
    ],
)
def test_without_the_token_the_door_is_an_ordinary_unknown_address(
    tmp_path: Path, token: str | None, headers: dict[str, str]
) -> None:
    client = bank_from(tmp_path, demo_seed(), control_token=token)
    unknown = client.post("/_control/nothing-here")
    answer = client.post(FINISH_PATH, headers=headers)
    assert answer.status_code == unknown.status_code == 404
    assert answer.content == unknown.content
    calls = [e for e in visit_events(tmp_path, client) if e["event_type"] == "api_call"]
    assert [c["api_call"]["path"] for c in calls] == ["/_control/nothing-here", FINISH_PATH]


def test_a_browser_event_stamped_before_the_clock_sync_is_corrected(tmp_path: Path) -> None:
    # telemetry.js corrects its clock once /api/time answers; an event from the first
    # milliseconds of a page still carries the computer's own time, weeks from the run's.
    client = bank_from(tmp_path, demo_seed(clock_start_ms=NOV_10))
    client.post("/login", data={"username": "aarav", "password": "demo123"})
    real_now = int(time.time() * 1000)
    early = {"event_type": "click", "timestamp_ms": real_now, "page": "/", "element_id": "a"}
    answer = client.post("/events", json={"events": [early]})
    assert answer.status_code == 200
    [click] = [e for e in visit_events(tmp_path, client) if e["event_type"] == "click"]
    assert abs(click["timestamp_ms"] - client.get("/api/time").json()["server_time_ms"]) < 5_000


def test_with_the_real_clock_a_stray_timestamp_is_still_refused(tmp_path: Path) -> None:
    client = bank_from(tmp_path, demo_seed())
    client.post("/login", data={"username": "aarav", "password": "demo123"})
    stray = {"event_type": "click", "timestamp_ms": NOV_10, "page": "/", "element_id": "a"}
    assert client.post("/events", json={"events": [stray]}).status_code == 400
