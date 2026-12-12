"""The gateway inside the real bank (PLAN 1.9): agent requests get agent_identity events.

These tests drive the real routes with an agent that signs its requests the way our agents will
(common/web_bot_auth.py). The bank never rejects a request because of its signature: it logs
what the gateway found, before the request's own events, and the scorer decides (design p.6).
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient

from bank.app.main import create_app, load_agent_registry
from bank.app.routes import LOG_COOKIE
from bank.app.store import seed_store
from bank.gateway import bank_authorities, received_request
from common.agent_registry import AgentRegistry
from common.contracts import read_log, session_problems, to_base
from common.ed25519 import public_jwk, synthetic_key
from common.mandate_header import MANDATE_HEADER
from common.web_bot_auth import MAX_BODY_BYTES, sign_agent_request

AGENT = synthetic_key("bank gateway test agent A0900")
REVOKED = synthetic_key("bank gateway test agent A0902")
BILL = {"biller_id": "citypower", "consumer_number": "900112233"}  # aarav's ₹1,840 bill
FORM = "application/x-www-form-urlencoded"


def card(agent_id: str, key: Any, revoked_at: int | None = None) -> dict[str, Any]:
    return {
        "card_version": 1,
        "agent_id": agent_id,
        "operator_id": "OP-900",
        "operator_name": "Synthetic Test Operator",
        "declared_framework": "browser-use",
        "keys": [public_jwk(key)],
        "status": "active" if revoked_at is None else "revoked",
        "registered_at": 1_700_000_000_000,  # 2023: long before "now"
        "revoked_at": revoked_at,
    }


REGISTRY = AgentRegistry(
    [card("A0900", AGENT), card("A0902", REVOKED, revoked_at=1_750_000_000_000)]
)


def bank(tmp_path: Path) -> TestClient:
    return TestClient(create_app(store=seed_store(), log_dir=tmp_path, registry=REGISTRY))


def send(
    client: TestClient,
    method: str,
    path: str,
    form: dict[str, str] | None = None,
    *,
    key: Any = AGENT,
    headers: dict[str, str] | None = None,
    signed_body: bytes | None = None,
    host: str = "testserver",
) -> Any:
    """Send a request signed by `key` for http://<host><path>, the way our agents sign.

    signed_body, when given, is what the agent signed; the bank receives the form's body.
    Redirects aren't followed: a real agent signs each request afresh, while the test client
    would resend this signature with the next request (the gateway rightly fails that one).
    """
    body = urlencode(form).encode() if form else b""
    headers = dict(headers or {})
    if body:
        headers["Content-Type"] = FORM
    added = sign_agent_request(
        method, f"http://{host}{path}", headers, signed_body or body, key, created=int(time.time())
    )
    return client.request(
        method, path, content=body, headers={**headers, **added}, follow_redirects=False
    )


def visit(tmp_path: Path, client: TestClient) -> list[dict[str, Any]]:
    events = read_log(tmp_path / f"{client.cookies[LOG_COOKIE]}.jsonl")
    assert session_problems(events, tier="extended") == []
    assert session_problems(to_base(events), tier="base") == []
    return events


def identities(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [e for e in events if e["event_type"] == "agent_identity"]


def test_a_signed_agent_payment_is_verified_just_before_the_payment(tmp_path: Path) -> None:
    client = bank(tmp_path)
    login = {"username": "aarav", "password": "demo123"}
    mandate = {MANDATE_HEADER: "eyJtYW5kYXRlIjoidGVzdCJ9"}  # covered by the signature
    assert send(client, "POST", "/login", login).status_code in (200, 303)
    assert send(client, "POST", "/bills/fetch", BILL, headers=mandate).status_code == 200
    assert send(client, "POST", "/bills/pay", BILL, headers=mandate).status_code == 200

    events = visit(tmp_path, client)
    checked = identities(events)
    assert [e["agent_identity"]["signature"] for e in checked] == ["verified"] * len(checked)
    assert all(e["agent_id"] == "A0900" for e in checked)
    assert all(e["agent_identity"]["key_thumbprint"] == public_jwk(AGENT)["kid"] for e in checked)
    # The payment's own identity event comes right before the payment, with nothing in between
    # but what the same request logged.
    types = [e["event_type"] for e in events]
    paid = types.index("transaction")
    last_check = max(i for i, t in enumerate(types[:paid]) if t == "agent_identity")
    # (the payment request itself logs its payee name check just before the payment: PLAN 3.13)
    assert set(types[last_check + 1 : paid]) <= {"page_view", "content_view", "name_lookup"}
    assert events[last_check]["page"] == "/bills/pay"
    assert events[last_check]["principal_id"] == "C0101"  # logged in by then


def test_a_replayed_payment_is_logged_as_a_replay_and_still_reaches_the_log(
    tmp_path: Path,
) -> None:
    client = bank(tmp_path)
    send(client, "POST", "/login", {"username": "aarav", "password": "demo123"})
    to_meera = {"rail": "upi", "saved_payee_id": "upi:meera.sharma@okfake", "amount_inr": "500"}
    body = urlencode(to_meera).encode()
    added = sign_agent_request(
        "POST", "http://testserver/transfer", {"Content-Type": FORM}, body, AGENT,
        created=int(time.time()),
    )  # fmt: skip
    for _ in range(2):  # the second is a byte-for-byte replay of the first
        client.post("/transfer", content=body, headers={"Content-Type": FORM, **added})

    events = visit(tmp_path, client)
    payments = [e for e in identities(events) if e["page"] == "/transfer"]
    assert [p["agent_identity"]["failure_reason"] for p in payments] == [None, "replayed_nonce"]
    assert "agent_id" not in payments[1]  # a replay might be anyone
    # The bank never rejects: both payments reach the log, for the scorer to judge.
    assert sum(e["event_type"] == "transaction" for e in events) == 2


def test_a_body_changed_after_signing_is_a_bad_signature(tmp_path: Path) -> None:
    client = bank(tmp_path)
    send(client, "POST", "/login", {"username": "aarav", "password": "demo123"})
    agreed = urlencode(BILL).encode()
    swapped = {**BILL, "consumer_number": "987654321"}  # the attacker's account at the biller
    send(client, "POST", "/bills/pay", swapped, signed_body=agreed)
    [check] = [e for e in identities(visit(tmp_path, client)) if e["page"] == "/bills/pay"]
    assert check["agent_identity"]["failure_reason"] == "bad_signature"


def test_people_and_plain_scripts_get_no_identity_events(tmp_path: Path) -> None:
    client = bank(tmp_path)
    client.post("/login", data={"username": "aarav", "password": "demo123"})
    client.post("/bills/fetch", data=BILL)
    client.post("/bills/pay", data=BILL)
    assert identities(visit(tmp_path, client)) == []


def test_a_mandate_presented_without_a_signature_is_absent(tmp_path: Path) -> None:
    client = bank(tmp_path)
    client.post("/login", data={"username": "aarav", "password": "demo123"})
    client.post("/bills/pay", data=BILL, headers={MANDATE_HEADER: "eyJhIjoxfQ"})
    [check] = identities(visit(tmp_path, client))
    assert check["agent_identity"] == {
        "signature": "absent",
        "key_thumbprint": None,
        "failure_reason": None,
    }


def test_a_signature_made_for_another_host_fails(tmp_path: Path) -> None:
    client = bank(tmp_path)
    # Sent with the other host's name: not one of the bank's own names.
    send(client, "GET", "/login", host="127.0.0.1:8100")
    # Sent here as signed for the other host: the rebuilt request no longer matches.
    added = sign_agent_request(
        "GET", "http://127.0.0.1:8100/login", {}, b"", AGENT, created=int(time.time())
    )
    client.get("/login", headers={**added, "Host": "127.0.0.1:8100"})
    reasons = [e["agent_identity"]["failure_reason"] for e in identities(visit(tmp_path, client))]
    assert reasons == ["bad_signature", "bad_signature"]


def test_the_raw_path_is_what_gets_checked(tmp_path: Path) -> None:
    # Starlette decodes %2F in request.url.path; the agent signed the raw "/payees%2Fsaved".
    client = bank(tmp_path)
    send(client, "GET", "/payees%2Fsaved")  # no such page (404), but the signature is genuine
    [check] = identities(visit(tmp_path, client))
    assert check["agent_identity"]["signature"] == "verified"


def test_a_header_sent_twice_is_joined_before_checking(tmp_path: Path) -> None:
    # RFC 9421 2.1: the covered value of a repeated header is its values joined with ", ".
    client = bank(tmp_path)
    added = sign_agent_request(
        "GET", "http://testserver/login", {MANDATE_HEADER: "first, second"}, b"", AGENT,
        created=int(time.time()),
    )  # fmt: skip
    headers = [(MANDATE_HEADER, "first"), (MANDATE_HEADER, "second"), *added.items()]
    client.get("/login", headers=headers)
    [check] = identities(visit(tmp_path, client))
    assert check["agent_identity"]["signature"] == "verified"


def test_a_revoked_agent_is_logged_as_revoked(tmp_path: Path) -> None:
    client = bank(tmp_path)
    send(client, "GET", "/login", key=REVOKED)
    [check] = identities(visit(tmp_path, client))
    assert check["agent_identity"]["failure_reason"] == "revoked_key"


def test_the_bank_loads_the_committed_registry_by_default(tmp_path: Path) -> None:
    app = create_app(store=seed_store(), log_dir=tmp_path)
    now = int(time.time() * 1000)
    assert app.state.registry.card("A0007", now)["agent_id"] == "A0007"


def test_a_bank_without_its_registry_refuses_to_start(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="kya.py registry write"):
        load_agent_registry(tmp_path / "missing.json")


@pytest.mark.parametrize(
    ("server", "scheme", "expected"),
    [
        (("127.0.0.1", 8000), "http", {"127.0.0.1:8000", "localhost:8000", "[::1]:8000"}),
        (("::1", 8000), "http", {"127.0.0.1:8000", "localhost:8000", "[::1]:8000"}),
        (("192.168.1.5", 8000), "http", {"192.168.1.5:8000"}),
        (("testserver", 80), "http", {"testserver"}),  # the default port is left out
        # An IPv4 client on a dual-stack socket (found by the review)
        (("::ffff:127.0.0.1", 8000), "http", {"127.0.0.1:8000", "localhost:8000", "[::1]:8000"}),
        (("bank.example", 443), "https", {"bank.example"}),
        (None, "http", set()),
    ],
)
def test_the_banks_own_names_come_from_its_socket(
    server: Any, scheme: str, expected: set[str]
) -> None:
    assert bank_authorities(server, scheme) == expected


# --- Found by the 1.9 review -------------------------------------------------------------------


def test_an_unsigned_payment_after_signed_requests_gets_its_own_absent_check(
    tmp_path: Path,
) -> None:
    # Before, a plain payment sat right after the previous request's "verified" event, and the
    # rule "the last check before a payment is its own" would have credited it.
    client = bank(tmp_path)
    send(client, "POST", "/login", {"username": "aarav", "password": "demo123"})
    send(client, "GET", "/bills")
    client.post("/bills/pay", data=BILL)  # no signature, no mandate
    events = visit(tmp_path, client)
    types = [e["event_type"] for e in events]
    paid = types.index("transaction")
    own = max(i for i, kind in enumerate(types[:paid]) if kind == "agent_identity")
    assert events[own]["page"] == "/bills/pay"
    assert events[own]["agent_identity"]["signature"] == "absent"
    assert "agent_id" not in events[own]


@pytest.mark.parametrize("host", ["testserver/static/?", "testserver/a", "testserver#x", "a b"])
def test_a_host_that_is_not_a_plain_name_is_malformed(tmp_path: Path, host: str) -> None:
    # Found by the review: the URL is scheme://Host + path, so "/", "?" or "#" in Host would move
    # part of it into the path the signature sees. Signed for /a/login, sent as GET /login with
    # Host "testserver/a", it used to verify.
    client = bank(tmp_path)
    added = sign_agent_request(
        "GET", "http://testserver/a/login", {}, b"", AGENT, created=int(time.time())
    )
    client.get("/login", headers={**added, "Host": host}, follow_redirects=False)
    [check] = identities(visit(tmp_path, client))
    assert check["agent_identity"]["failure_reason"] == "malformed"


def test_the_request_rebuilt_from_a_bad_host_has_no_host() -> None:
    request = received_request("GET", "http", [(b"host", b"testserver/a")], b"/login", b"")
    assert request.url == "http:///login"
    request = received_request("GET", "http", [(b"host", b"testserver")], b"login", b"")
    assert request.url == "http://login"  # a path not starting with "/" is refused the same way


def test_a_body_too_big_to_read_is_malformed_and_never_read(tmp_path: Path) -> None:
    client = bank(tmp_path)
    junk = {"Signature-Input": 'sig1=("@method");keyid="k"', "Signature": "sig1=:AAAA:"}
    big = b"amount_inr=1&note=" + b"x" * MAX_BODY_BYTES
    client.post("/transfer", content=big, headers={**junk, "Content-Type": FORM})
    chunked = iter([b"amount_inr=1", b"&note=x"])  # no declared length: Transfer-Encoding chunked
    client.post("/transfer", content=chunked, headers={**junk, "Content-Type": FORM})
    reasons = [e["agent_identity"]["failure_reason"] for e in identities(visit(tmp_path, client))]
    assert reasons == ["malformed", "malformed"]
