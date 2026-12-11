"""Payments fail closed (the bank bugs found during 1.7, fixed in 2.1).

1. A transfer of "nan" or "inf" is refused before anything is logged or paid.
2. If a payment's own transaction event can't be written, the payment is refused, never sent
   to the scorer without it.
3. A browser event that isn't strict JSON (a lone surrogate) is dropped on its own; it can't
   poison the visit's log.
4. An allowed payment the rails refuse (too little balance) still gets its payment_outcome
   (contract 1.10.1: allow -> executed or declined).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from bank.app.logger import SessionLogger, now_ms
from bank.app.main import create_app
from bank.app.routes import LOG_COOKIE
from bank.app.store import BankStore, seed_store
from common.contracts import read_log, session_problems

AARAV_BALANCE = 84500.0  # aarav (C0101) in bank/app/seed.json


def logged_in(tmp_path: Path, store: BankStore | None = None) -> tuple[TestClient, str, BankStore]:
    store = store if store is not None else seed_store()
    client = TestClient(create_app(store=store, log_dir=tmp_path))
    client.post("/login", data={"username": "aarav", "password": "demo123"})
    return client, client.cookies[LOG_COOKIE], store


def events_of(tmp_path: Path, sid: str) -> list[dict[str, Any]]:
    events = read_log(tmp_path / f"{sid}.jsonl")
    assert session_problems(events, tier="extended") == []
    return events


def transfer(client: TestClient, amount: str) -> int:
    form = {"rail": "upi", "manual_identifier": "meera.sharma@okfake", "amount_inr": amount}
    return client.post("/transfer", data=form).status_code


@pytest.mark.parametrize("amount", ["nan", "NaN", "inf", "-inf", "1e400"])
def test_a_non_finite_amount_is_refused_and_logs_no_payment(tmp_path: Path, amount: str) -> None:
    client, sid, store = logged_in(tmp_path)
    assert transfer(client, amount) == 400
    assert store.customers["C0101"].balance_inr == AARAV_BALANCE
    kinds = {event["event_type"] for event in events_of(tmp_path, sid)}
    assert "transaction" not in kinds and "payment_outcome" not in kinds


def test_a_payment_whose_event_is_not_written_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, sid, store = logged_in(tmp_path)
    original = SessionLogger.append
    asked: list[object] = []

    def drop_transactions(self: SessionLogger, session_id: str, event: dict[str, Any]):
        if event.get("event_type") == "transaction":
            return None  # as if the event had failed its contract check
        return original(self, session_id, event)

    monkeypatch.setattr(SessionLogger, "append", drop_transactions)
    monkeypatch.setattr("bank.app.routes.ask_scorer", lambda *a, **k: asked.append(1) or {})
    assert transfer(client, "500") == 400
    assert asked == []  # the scorer is never asked about a payment missing from the log
    assert store.customers["C0101"].balance_inr == AARAV_BALANCE
    assert "payment_outcome" not in {e["event_type"] for e in events_of(tmp_path, sid)}


def test_a_lone_surrogate_drops_only_its_own_event(tmp_path: Path) -> None:
    client, sid, _ = logged_in(tmp_path)
    start = events_of(tmp_path, sid)[-1]["timestamp_ms"]

    # Sent as raw text holding the escape "\ud800", as a browser could; Python's reader turns
    # it into half a UTF-16 pair, which can't be written back as UTF-8.
    def click(offset: int, element_id: str) -> str:
        return (
            f'{{"event_type":"click","timestamp_ms":{start + offset},'
            f'"page":"/","element_id":"{element_id}"}}'
        )

    body = f'{{"events": [{click(1, "a")}, {click(2, "\\ud800")}]}}'
    client.post("/events", content=body, headers={"content-type": "application/json"})
    assert transfer(client, "500") == 200  # the visit still logs and pays normally
    clicks = [e for e in events_of(tmp_path, sid) if e["event_type"] == "click"]
    assert [c["element_id"] for c in clicks] == ["a"]


def test_an_allowed_payment_the_rails_refuse_keeps_its_outcome(tmp_path: Path) -> None:
    client, sid, store = logged_in(tmp_path)
    assert transfer(client, str(AARAV_BALANCE + 1)) == 400  # more than aarav has
    assert store.customers["C0101"].balance_inr == AARAV_BALANCE
    [outcome] = [e for e in events_of(tmp_path, sid) if e["event_type"] == "payment_outcome"]
    assert outcome["payment_outcome"]["decided_action"] == "allow"
    assert outcome["payment_outcome"]["status"] == "declined"


def test_the_scorer_is_sent_the_events_up_to_the_payment_bounded(tmp_path: Path, monkeypatch):
    # The 2.6 review: a visit padded with telemetry grew too large to score (413 -> step-up), and
    # a batch landing between the payment's event and the read was sent but not replayed. The
    # bank now sends common.scoring_input.scorer_input: arrived by the payment, then bounded.
    sent: list[list[dict[str, Any]]] = []

    def scorer(events, **_kw):
        sent.append(events)
        return {"action": "block"}

    monkeypatch.setattr("bank.app.routes.ask_scorer", scorer)
    client = TestClient(create_app(store=seed_store(), log_dir=tmp_path))
    client.post("/login", data={"username": "aarav", "password": "demo123"})
    for _ in range(6):  # 30 batches, 6,000 pointer samples
        batch = [
            {"event_type": "mouse_move", "page": "/transfer", "timestamp_ms": now_ms(),
             "mouse_move": {"points": [{"dt_ms": 16, "x": 1.0, "y": 2.0}] * 200}}
        ] * 5  # fmt: skip
        assert client.post("/events", json={"events": batch}).status_code == 200
    client.post(
        "/transfer",
        data={"rail": "upi", "manual_identifier": "rohan.verma@okfake", "amount_inr": "200"},
    )
    events = sent[-1]
    assert any(e["event_type"] == "transaction" for e in events)
    samples = sum(len(e.get("mouse_move", {}).get("points", [])) for e in events)
    assert 0 < samples <= 1_000
