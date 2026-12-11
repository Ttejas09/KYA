"""How an agent signs its requests (PLAN 1.9): Web Bot Auth with our stricter local policy."""

from __future__ import annotations

from typing import Any

import pytest

from common.ed25519 import public_jwk, synthetic_key
from common.http_signatures import HttpRequest, content_digest_matches, verify_request
from common.mandate_header import MANDATE_HEADER
from common.web_bot_auth import (
    MAX_BODY_BYTES,
    MAX_VALIDITY_S,
    TAG,
    new_nonce,
    required_components,
    sign_agent_request,
)

KEY = synthetic_key("web bot auth test agent")
JWK = public_jwk(KEY)
NOW = 1_795_000_000  # Unix seconds
BANK = "127.0.0.1:8000"
FORM = {"Content-Type": "application/x-www-form-urlencoded"}


def signed(method: str, url: str, headers: dict[str, str], body: bytes = b"", **kw: Any):
    """The request as the bank receives it: the agent's headers plus the signing headers."""
    added = sign_agent_request(method, url, headers, body, KEY, created=NOW, **kw)
    return HttpRequest(method, url, {**headers, **added}), added


def check(request: HttpRequest):
    return verify_request(request, lambda kid: JWK if kid == JWK["kid"] else None, authority=BANK)


def test_a_signed_get_verifies_and_carries_the_drafts_parameters() -> None:
    request, _ = signed("GET", f"http://{BANK}/", {})
    result = check(request)
    assert result.signature == "verified"
    assert result.covered == ("@method", "@authority", "@path")
    assert result.keyid == JWK["kid"]  # keyid = the key's JWK thumbprint
    assert result.params["tag"] == TAG == "web-bot-auth"
    assert result.params["created"] == NOW
    assert result.params["expires"] == NOW + 60
    assert len(result.params["nonce"]) == 86  # 64 random bytes in base64url


def test_the_query_is_covered_when_there_is_one() -> None:
    request, _ = signed("GET", f"http://{BANK}/transfer?payee=upi:ramesh@okfake", {})
    assert "@query" in check(request).covered
    changed = HttpRequest(
        "GET", f"http://{BANK}/transfer?payee=upi:attacker@okfake", request.headers
    )
    assert check(changed).signature == "failed"


def test_a_body_is_signed_through_its_digest() -> None:
    body = b"amount=1840&biller_id=citypower"
    request, added = signed("POST", f"http://{BANK}/bills/pay", FORM, body)
    result = check(request)
    assert result.signature == "verified"
    assert "content-digest" in result.covered
    assert content_digest_matches(added["Content-Digest"], body)
    assert not content_digest_matches(added["Content-Digest"], body.replace(b"1840", b"18400"))


def test_a_presented_mandate_is_covered_so_it_cannot_be_swapped() -> None:
    request, _ = signed(
        "POST", f"http://{BANK}/transfer", {MANDATE_HEADER: "eyJhIjoxfQ", **FORM}, b"x=1"
    )
    assert "kya-mandate" in check(request).covered
    swapped = HttpRequest("POST", request.url, {**request.headers, MANDATE_HEADER: "eyJhIjoyfQ"})
    assert check(swapped).signature == "failed"


def test_required_components_follow_the_request() -> None:
    assert required_components("http://b/x", b"", {}) == ("@method", "@authority", "@path")
    assert required_components("http://b/x?q=1", b"a", {"KYA-Mandate": "m"}) == (
        "@method", "@authority", "@path", "@query", "content-digest", "content-type", "kya-mandate",
    )  # fmt: skip


def test_each_signature_gets_a_fresh_nonce() -> None:
    _, first = signed("GET", f"http://{BANK}/", {})
    _, second = signed("GET", f"http://{BANK}/", {})
    assert first["Signature-Input"] != second["Signature-Input"]
    assert new_nonce() != new_nonce()


@pytest.mark.parametrize("validity_s", [0, -1, MAX_VALIDITY_S + 1, True])
def test_a_signature_is_valid_for_at_most_five_minutes(validity_s: Any) -> None:
    with pytest.raises(ValueError, match="valid for"):
        sign_agent_request("GET", f"http://{BANK}/", {}, b"", KEY, validity_s=validity_s)


@pytest.mark.parametrize("nonce", ["", "short", "has space in it but long enough", "x" * 129])
def test_a_nonce_must_be_long_random_base64url(nonce: str) -> None:
    with pytest.raises(ValueError, match="nonce"):
        sign_agent_request("GET", f"http://{BANK}/", {}, b"", KEY, nonce=nonce)


def test_a_stale_digest_header_is_replaced_by_the_bodys_own() -> None:
    body = b"amount=1"
    _, added = signed(
        "POST", f"http://{BANK}/transfer", {"content-digest": "sha-256=:AA==:", **FORM}, body
    )
    assert content_digest_matches(added["Content-Digest"], body)


def test_the_content_type_is_covered_because_it_decides_how_the_body_is_read() -> None:
    # Found by the 1.9 review: a multipart note holding "&amount_inr=9000&..." becomes a
    # different payment if the type is switched to a URL-encoded form on the way.
    body = b"amount_inr=500"
    request, _ = signed("POST", f"http://{BANK}/transfer", FORM, body)
    assert "content-type" in check(request).covered
    switched = HttpRequest(
        "POST", request.url, {**request.headers, "Content-Type": "multipart/form-data; boundary=x"}
    )
    assert check(switched).signature == "failed"


def test_a_body_without_a_content_type_or_too_big_is_refused() -> None:
    url = f"http://{BANK}/transfer"
    with pytest.raises(ValueError):
        sign_agent_request("POST", url, {}, b"amount_inr=500", KEY)  # no Content-Type to cover
    with pytest.raises(ValueError, match="at most"):
        sign_agent_request("POST", url, FORM, b"x" * (MAX_BODY_BYTES + 1), KEY)
