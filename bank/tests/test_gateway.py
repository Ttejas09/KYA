"""The gateway's signature check (PLAN 1.9, design p.14): every outcome, and their order.

PLAN 1.9 names six cases: a valid signature, a tampered body, the wrong key, an expired
signature, a replayed nonce and an unsigned request. The rest come from what 1.1, 1.7 and 1.8
left for the gateway (PLAN 1.9).
"""

from __future__ import annotations

from typing import Any

import pytest

from bank.gateway import IdentityResult, NonceMemory, check_agent_request
from common.agent_registry import AgentRegistry
from common.ed25519 import public_jwk, synthetic_key
from common.http_signatures import HttpRequest, sign_request
from common.mandate_header import MANDATE_HEADER
from common.web_bot_auth import CLOCK_SKEW_S, sign_agent_request

AGENT = synthetic_key("gateway test agent A0900")  # registered and active
REVOKED = synthetic_key("gateway test agent A0902")  # registered, revoked later
STRANGER = synthetic_key("gateway test stranger")  # never registered
REGISTERED_MS = 1_790_000_000_000
REVOKED_MS = 1_794_000_000_000
NOW_S = 1_795_000_000
NOW_MS = NOW_S * 1000
BANK = "127.0.0.1:8000"
OWN = frozenset({BANK, "localhost:8000"})


def card(agent_id: str, key: Any, revoked_at: int | None = None) -> dict[str, Any]:
    return {
        "card_version": 1,
        "agent_id": agent_id,
        "operator_id": "OP-900",
        "operator_name": "Synthetic Test Operator",
        "declared_framework": "browser-use",
        "keys": [public_jwk(key)],
        "status": "active" if revoked_at is None else "revoked",
        "registered_at": REGISTERED_MS,
        "revoked_at": revoked_at,
    }


REGISTRY = AgentRegistry([card("A0900", AGENT), card("A0902", REVOKED, revoked_at=REVOKED_MS)])


def kid(key: Any) -> str:
    return public_jwk(key)["kid"]


def agent_request(
    method: str = "GET",
    path: str = "/",
    body: bytes = b"",
    headers: dict[str, str] | None = None,
    key: Any = AGENT,
    created: int = NOW_S,
    **kw: Any,
) -> HttpRequest:
    """A request signed the way our agents sign (common/web_bot_auth.py)."""
    url = f"http://{BANK}{path}"
    headers = dict(headers or {})
    if body:
        headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
    added = sign_agent_request(method, url, headers, body, key, created=created, **kw)
    return HttpRequest(method, url, {**headers, **added})


def check(
    request: HttpRequest,
    body: bytes = b"",
    *,
    nonces: NonceMemory | None = None,
    now_ms: int = NOW_MS,
    own: frozenset[str] = OWN,
) -> IdentityResult:
    return check_agent_request(
        request,
        body,
        registry=REGISTRY,
        nonces=nonces if nonces is not None else NonceMemory(),
        now_ms=now_ms,
        own_authorities=own,
    )


# --- The six cases PLAN 1.9 names -------------------------------------------------------------


def test_a_valid_signature_is_verified_and_names_its_agent() -> None:
    result = check(agent_request())
    assert result == IdentityResult("verified", None, kid(AGENT), "A0900")
    assert result.event_details() == {
        "signature": "verified",
        "key_thumbprint": kid(AGENT),
        "failure_reason": None,
    }


def test_a_tampered_body_fails() -> None:
    body = b"amount=1840&consumer_number=123456789"
    request = agent_request("POST", "/bills/pay", body)
    assert check(request, body).signature == "verified"
    tampered = body.replace(b"123456789", b"987654321")  # the attacker's consumer number
    assert check(request, tampered) == IdentityResult("failed", "bad_signature", kid(AGENT))


def test_the_wrong_key_fails() -> None:
    # A key the registry doesn't know: unknown_key, with the thumbprint it claimed.
    assert check(agent_request(key=STRANGER)) == IdentityResult(
        "failed", "unknown_key", kid(STRANGER)
    )
    # A stranger's signature claiming the registered agent's keyid: bad_signature.
    url = f"http://{BANK}/"
    forged = sign_agent_request("GET", url, {}, b"", STRANGER, created=NOW_S)
    forged["Signature-Input"] = forged["Signature-Input"].replace(kid(STRANGER), kid(AGENT))
    assert check(HttpRequest("GET", url, forged)) == IdentityResult(
        "failed", "bad_signature", kid(AGENT)
    )


def test_an_expired_signature_fails_but_a_little_clock_skew_is_allowed() -> None:
    request = agent_request(created=NOW_S - 60, validity_s=60)  # expired at NOW_S
    edge = (NOW_S + CLOCK_SKEW_S) * 1000
    assert check(request, now_ms=edge).signature == "verified"
    late = (NOW_S + CLOCK_SKEW_S + 1) * 1000
    assert check(request, now_ms=late) == IdentityResult("failed", "expired", kid(AGENT))
    # Made "in the future" beyond the skew: outside its validity window too.
    early = agent_request(created=NOW_S + CLOCK_SKEW_S + 1)
    assert check(early).failure_reason == "expired"


def test_a_replayed_nonce_fails() -> None:
    nonces = NonceMemory()
    request = agent_request()
    assert check(request, nonces=nonces).signature == "verified"
    assert check(request, nonces=nonces) == IdentityResult("failed", "replayed_nonce", kid(AGENT))
    # Renaming the label (sig1 -> sig2) isn't signed, so it doesn't make the replay new.
    relabelled = HttpRequest(
        request.method,
        request.url,
        {name: value.replace("sig1=", "sig2=", 1) for name, value in request.headers.items()},
    )
    assert check(relabelled, nonces=nonces).failure_reason == "replayed_nonce"


def test_an_unsigned_request_is_absent() -> None:
    assert check(HttpRequest("GET", f"http://{BANK}/", {})) == IdentityResult("absent")
    # Presenting a mandate without signing is still unsigned: the mandate can't prove who sent it.
    with_mandate = HttpRequest("POST", f"http://{BANK}/transfer", {MANDATE_HEADER: "eyJhIjoxfQ"})
    assert check(with_mandate, b"amount=1") == IdentityResult("absent")


# --- What 1.1, 1.7 and 1.8 left for the gateway ------------------------------------------------


def test_a_revoked_agent_fails_only_after_its_revocation() -> None:
    assert check(agent_request(key=REVOKED)) == IdentityResult(
        "failed", "revoked_key", kid(REVOKED)
    )
    before_s = REVOKED_MS // 1000 - 10
    earlier = agent_request(key=REVOKED, created=before_s)
    assert check(earlier, now_ms=before_s * 1000).agent_id == "A0902"


def test_an_agent_is_unknown_before_its_registration() -> None:
    before_s = REGISTERED_MS // 1000 - 10
    request = agent_request(created=before_s)
    assert check(request, now_ms=before_s * 1000).failure_reason == "unknown_key"


def test_a_signature_made_for_another_host_fails() -> None:
    # A genuine signature for the attacker's site, replayed to the bank, names that host.
    url = "http://127.0.0.1:8100/"
    added = sign_agent_request("GET", url, {}, b"", AGENT, created=NOW_S)
    assert check(HttpRequest("GET", url, added)).failure_reason == "bad_signature"
    # The same request is fine where it was meant to go.
    assert check(HttpRequest("GET", url, added), own=frozenset({"127.0.0.1:8100"})).signature == (
        "verified"
    )


@pytest.mark.parametrize(
    ("what", "make"),
    [
        # The body's digest left uncovered: the body could be swapped freely.
        (
            "uncovered body",
            lambda: _signed("POST", "/transfer", ("@method", "@authority", "@path"), b"amount=1"),
        ),
        # A mandate added after signing: it could be swapped in transit (PLAN 1.7).
        ("uncovered mandate", lambda: _with_header(agent_request(), MANDATE_HEADER, "eyJhIjoxfQ")),
        # A query left uncovered: /transfer?payee=... could be changed on the way.
        (
            "uncovered query",
            lambda: _signed("GET", "/transfer?payee=x", ("@method", "@authority", "@path")),
        ),
        ("no tag", lambda: _signed("GET", "/", None, tag=None)),
        ("wrong tag", lambda: _signed("GET", "/", None, tag="web-bot-something")),
        ("no nonce", lambda: _signed("GET", "/", None, nonce=None)),
        ("short nonce", lambda: _signed("GET", "/", None, nonce="abc")),
        ("no expiry", lambda: _signed("GET", "/", None, expires=None)),
        ("valid for a day", lambda: _signed("GET", "/", None, expires=NOW_S + 86_400)),
        ("expires before created", lambda: _signed("GET", "/", None, expires=NOW_S - 1)),
    ],
)
def test_signatures_that_break_the_policy_are_malformed(what: str, make: Any) -> None:
    request, body = make()
    result = check(request, body)
    assert (result.signature, result.failure_reason) == ("failed", "malformed"), what


def _signed(
    method: str, path: str, covered: tuple[str, ...] | None, body: bytes = b"", **params: Any
) -> tuple[HttpRequest, bytes]:
    """A request signed with chosen parameters, bypassing our signer's own checks."""
    url = f"http://{BANK}{path}"
    request = HttpRequest(method, url, {})
    chosen = {"created": NOW_S, "expires": NOW_S + 60, "nonce": "n" * 43, "tag": "web-bot-auth"}
    chosen.update(params)
    added = sign_request(
        request, AGENT, covered=covered or ("@method", "@authority", "@path"), **chosen
    )
    return HttpRequest(method, url, added), body


def _with_header(request: HttpRequest, name: str, value: str) -> tuple[HttpRequest, bytes]:
    return HttpRequest(request.method, request.url, {**request.headers, name: value}), b""


def test_policy_is_judged_before_the_key() -> None:
    # An unknown key AND a missing tag: the form is judged first, so it's malformed.
    url = f"http://{BANK}/"
    added = sign_request(
        HttpRequest("GET", url, {}),
        STRANGER,
        covered=("@method", "@authority", "@path"),
        created=NOW_S,
        expires=NOW_S + 60,
        nonce="n" * 43,
    )
    assert check(HttpRequest("GET", url, added)).failure_reason == "malformed"


def test_a_keyid_that_is_not_a_thumbprint_is_unknown_and_not_logged_as_one() -> None:
    request, _ = _signed("GET", "/", None, keyid="not a thumbprint")
    assert check(request) == IdentityResult("failed", "unknown_key", None)


@pytest.mark.parametrize(
    "headers",
    [
        {"Signature": "sig1=:AAAA:"},  # a signature with no Signature-Input
        {"Signature-Input": "sig1=(", "Signature": "garbage"},
        {"signature": "a", "Signature": "b"},  # the same header twice in different casing
        {"Signature-Input": 'sig1=("@method");keyid="k"', "Signature": "sig1=:AAAA:"},
    ],
)
def test_unreadable_signature_headers_are_malformed_never_an_error(headers: dict[str, str]) -> None:
    assert check(HttpRequest("GET", f"http://{BANK}/", headers)).failure_reason == "malformed"


def test_only_a_verified_request_uses_up_its_nonce() -> None:
    # A forger who changes the body fails; the agent's genuine request with that nonce still passes.
    nonces = NonceMemory()
    body = b"amount=1840"
    request = agent_request("POST", "/bills/pay", body)
    assert check(request, b"amount=18400", nonces=nonces).failure_reason == "bad_signature"
    assert check(request, body, nonces=nonces).signature == "verified"


def test_the_nonce_memory_forgets_what_has_expired() -> None:
    nonces = NonceMemory()
    assert nonces.use("k", "n1", expires_s=100, now_s=50)
    assert not nonces.use("k", "n1", expires_s=100, now_s=60)  # a replay
    assert nonces.use("other key", "n1", expires_s=100, now_s=60)  # the nonce is per key
    assert len(nonces) == 2
    assert nonces.use("k", "n2", expires_s=500, now_s=100 + CLOCK_SKEW_S + 1)
    assert len(nonces) == 1  # n1's signatures can't pass the freshness check any more


# --- Found by the 1.9 review ----------------------------------------------------------------


def test_a_signed_body_stripped_on_the_way_fails_and_spares_the_nonce() -> None:
    # The digest is checked whenever it is covered, even against an empty body. Before, the
    # stripped copy passed, used up the nonce, and the real payment then looked like a replay.
    nonces = NonceMemory()
    body = b"amount=1840&consumer_number=123456789"
    request = agent_request("POST", "/bills/pay", body)
    assert check(request, b"", nonces=nonces).failure_reason == "bad_signature"
    assert check(request, body, nonces=nonces).signature == "verified"


def test_a_content_type_changed_on_the_way_fails() -> None:
    body = b"amount_inr=500"
    request = agent_request("POST", "/transfer", body)
    switched = HttpRequest(
        "POST", request.url, {**request.headers, "Content-Type": "multipart/form-data; boundary=x"}
    )
    assert check(switched, body).failure_reason == "bad_signature"


def test_the_gateway_clock_never_runs_backwards() -> None:
    # A verified request at T+66 lets the gateway forget T's nonce. If the computer's clock then
    # steps back to T+30, T's signature must not verify again (found by the review).
    nonces = NonceMemory()
    old = agent_request(created=NOW_S, validity_s=60)
    assert check(old, nonces=nonces).signature == "verified"
    later = agent_request(created=NOW_S + 66)
    assert check(later, nonces=nonces, now_ms=(NOW_S + 66) * 1000).signature == "verified"
    stepped_back = (NOW_S + 30) * 1000
    assert check(old, nonces=nonces, now_ms=stepped_back).failure_reason == "expired"


def test_a_nonce_is_kept_until_the_last_second_its_signature_could_pass() -> None:
    nonces = NonceMemory()
    assert nonces.use("k", "n1", expires_s=100, now_s=50)
    assert not nonces.use("k", "n1", expires_s=100, now_s=100 + CLOCK_SKEW_S)  # still a replay
