"""Mandates ride on payments (PLAN 1.7): the bank attaches the KYA-Mandate header, untouched.

An agent sends its mandate in the KYA-Mandate header (contracts/MANDATE.md). The bank copies it
onto the payment's transaction event exactly as presented, and never judges it: that's the
authority lane's job (PLAN 2.9), which must see forged and broken mandates in order to block them.
"""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from bank.app.main import create_app
from bank.app.routes import LOG_COOKIE
from bank.app.store import seed_store
from common.contracts import read_log, session_problems, to_base
from common.ed25519 import mandate_signature_valid, public_jwk, sign_mandate, synthetic_key
from common.mandate_header import MANDATE_HEADER, UNREADABLE, encode_mandate_header

EXAMPLE_MANDATE = Path(__file__).resolve().parents[2] / "contracts/examples/mandate.example.json"
C0101_KEY = synthetic_key("principal C0101")  # aarav's first phone (simulation/principals)
BILL = {"biller_id": "citypower", "consumer_number": "900112233"}  # aarav's ₹1,840 bill


def aarav_mandate() -> dict[str, Any]:
    """Aarav (C0101) lets an agent pay his CityPower bill and two people, signed by his phone."""
    mandate = json.loads(EXAMPLE_MANDATE.read_text(encoding="utf-8"))
    mandate.update(
        principal_id="C0101",
        principal_key_id=None,  # sign_mandate fills in the signing key's id
        permitted_actions=["bill_payment", "transfer", "merchant_payment", "request_payment"],
        allowed_merchant_categories=["utilities", "electronics"],
        allowed_payees=[],  # broad, so every flow below fits inside it
    )
    return sign_mandate(mandate, C0101_KEY)


def logged_in(tmp_path: Path) -> tuple[TestClient, str]:
    client = TestClient(create_app(store=seed_store(), log_dir=tmp_path))
    client.post("/login", data={"username": "aarav", "password": "demo123"})
    return client, client.cookies[LOG_COOKIE]


def transactions(tmp_path: Path, sid: str) -> list[dict[str, Any]]:
    events = read_log(tmp_path / f"{sid}.jsonl")
    assert session_problems(events, tier="extended") == []
    return [event for event in events if event["event_type"] == "transaction"]


def test_a_payment_carries_the_mandate_exactly_as_presented(tmp_path: Path) -> None:
    client, sid = logged_in(tmp_path)
    mandate = aarav_mandate()
    sent = {MANDATE_HEADER: encode_mandate_header(mandate)}
    # Like an agent, send the header on every request, not just the payment.
    assert client.post("/bills/fetch", data=BILL, headers=sent).status_code == 200
    assert client.post("/bills/pay", data=BILL, headers=sent).status_code == 200

    events = read_log(tmp_path / f"{sid}.jsonl")
    assert session_problems(events, tier="extended") == []
    assert session_problems(to_base(events), tier="base") == []  # the brief's own format has it
    [payment] = [event for event in events if event["event_type"] == "transaction"]
    assert payment["agent_mandate"] == mandate
    # The customer's signature survives the bank's log, so the authority lane can check it.
    assert mandate_signature_valid(payment["agent_mandate"], public_jwk(C0101_KEY))
    # Only payments carry a mandate; the header on other requests is never logged.
    assert all("agent_mandate" not in e for e in events if e["event_type"] != "transaction")


def test_every_payment_flow_attaches_it(tmp_path: Path) -> None:
    client, sid = logged_in(tmp_path)
    sent = {MANDATE_HEADER: encode_mandate_header(aarav_mandate())}
    to_meera = {"rail": "upi", "saved_payee_id": "upi:meera.sharma@okfake", "amount_inr": "500"}
    payments = [
        ("/transfer", to_meera),
        ("/shop/buy", {"product_id": "prod_earbuds"}),
        ("/bills/pay", BILL),
        ("/requests/req_101/respond", {"decision": "pay"}),
    ]
    for path, form in payments:
        assert client.post(path, data=form, headers=sent).status_code == 200

    logged = transactions(tmp_path, sid)
    assert [e["transaction"]["action"] for e in logged] == [
        "transfer",
        "merchant_payment",
        "bill_payment",
        "request_payment",
    ]
    assert all(e["agent_mandate"] == aarav_mandate() for e in logged)


def test_a_payment_without_the_header_has_no_mandate(tmp_path: Path) -> None:
    client, sid = logged_in(tmp_path)
    assert client.post("/bills/pay", data=BILL).status_code == 200
    [payment] = transactions(tmp_path, sid)
    assert "agent_mandate" not in payment  # a person paying, or an agent with no mandate


def test_a_mandate_strict_json_cant_hold_never_stops_the_scorer_deciding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Found by the independent review. A mandate holding 1e400 (read by Python as infinity) or
    # "\ud800" (half a UTF-16 pair) used to reach the log as it was. Then no request to the
    # scorer could be encoded, so every payment for the rest of the visit went unscored
    # (step-up, "degraded") instead of blocked. Now it's logged as unreadable, and the scorer
    # still gets the whole visit and decides.
    asked: list[list[dict[str, Any]]] = []

    def scorer_that_blocks(events: list[dict[str, Any]], **_: Any) -> dict[str, str]:
        httpx.Request("POST", "http://scorer.test/score", json={"events": events})  # as ask_scorer
        asked.append(events)
        return {"action": "block"}

    monkeypatch.setattr("bank.app.routes.ask_scorer", scorer_that_blocks)
    client, sid = logged_in(tmp_path)
    to_meera = {"rail": "upi", "saved_payee_id": "upi:meera.sharma@okfake", "amount_inr": "100"}
    for raw in (b'{"max_amount_per_txn": 1e400}', b'{"purpose_text": "\\ud800"}'):
        sent = {MANDATE_HEADER: base64.urlsafe_b64encode(raw).rstrip(b"=").decode()}
        assert client.post("/transfer", data=to_meera, headers=sent).status_code == 403  # blocked
    assert len(asked) == 2
    logged = transactions(tmp_path, sid)
    assert [e["agent_mandate"] for e in logged] == [{UNREADABLE: "not_json"}] * 2


@pytest.mark.parametrize(
    ("headers", "reason"),
    [
        ([(MANDATE_HEADER, "this is not base64url!")], "not_base64url"),
        (
            [
                (MANDATE_HEADER, encode_mandate_header(aarav_mandate())),
                (MANDATE_HEADER, encode_mandate_header({"max_amount_per_txn": 99999})),
            ],
            "several",
        ),
    ],
)
def test_an_unreadable_mandate_still_reaches_the_log(
    tmp_path: Path, headers: list[tuple[str, str]], reason: str
) -> None:
    # Dropping it would make a broken mandate look like no mandate (only a step-up); refusing
    # the request would hide the attempt. Logged as unreadable, the authority lane blocks it.
    client, sid = logged_in(tmp_path)
    assert client.post("/bills/pay", data=BILL, headers=headers).status_code == 200
    [payment] = transactions(tmp_path, sid)
    assert payment["agent_mandate"] == {UNREADABLE: reason}
