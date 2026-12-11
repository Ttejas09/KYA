"""HTTP request signatures (common/http_signatures.py, RFC 9421, design p.14).

The fixed values are copied from the RFC texts, with RFC 8792 line wrapping undone:
RFC 9421 Appendix B.1.4 (test-key-ed25519), B.2 (test-request) and B.2.6 (signing it with
Ed25519), and RFC 9530 Appendix B.1 and B.2 (Content-Digest examples).
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from common.ed25519 import private_key_from_seed, public_jwk, synthetic_key
from common.http_signatures import (
    HttpRequest,
    component_value,
    content_digest,
    content_digest_matches,
    sign_request,
    signature_base,
    verify_request,
)
from common.jwk import b64url_decode

# RFC 9421 B.1.4, the JWK form of test-key-ed25519.
RFC_KEY_D = "n4Ni-HpISpVObnQMW0wOhCKROaIKqKtW_2ZYb2p9KcU"
RFC_KEY_X = "JrQLj5P_89iXES9-vFgrIy29clF9CC_oPPsw3c5D0bs"
RFC_KEY = private_key_from_seed(b64url_decode(RFC_KEY_D))
RFC_JWK = {"kty": "OKP", "crv": "Ed25519", "x": RFC_KEY_X}

# RFC 9421 B.2, test-request.
BODY = b'{"hello": "world"}'
SHA512_DIGEST = (
    "sha-512=:WZDPaVn/7XgHaAy8pmojAkGWoRx2UFChF41A2svX+T"
    "aPm+AbwAgBWnrIiYllu7BNNyealdVLvRwEmTHWXvJwew==:"
)
TEST_REQUEST = HttpRequest(
    "POST",
    "https://example.com/foo?param=Value&Pet=dog",
    {
        "Host": "example.com",
        "Date": "Tue, 20 Apr 2021 02:07:55 GMT",
        "Content-Type": "application/json",
        "Content-Digest": SHA512_DIGEST,
        "Content-Length": "18",
    },
)

# RFC 9421 B.2.6.
B26_COVERED = ("date", "@method", "@path", "@authority", "content-type", "content-length")
B26_PARAMS = (("created", 1618884473), ("keyid", "test-key-ed25519"))
B26_BASE = (
    '"date": Tue, 20 Apr 2021 02:07:55 GMT\n'
    '"@method": POST\n'
    '"@path": /foo\n'
    '"@authority": example.com\n'
    '"content-type": application/json\n'
    '"content-length": 18\n'
    '"@signature-params": ("date" "@method" "@path" "@authority" "content-type" '
    '"content-length");created=1618884473;keyid="test-key-ed25519"'
)
B26_HEADERS = {
    "Signature-Input": 'sig-b26=("date" "@method" "@path" "@authority" "content-type" '
    '"content-length");created=1618884473;keyid="test-key-ed25519"',
    "Signature": "sig-b26=:wqcAqbmYJ2ji2glfAMaRy4gruYYnx2nEFN2HN6jrnDnQCK1u02Gb04v9EDgwUPiu4A0w6"
    "vuQv5lIp5WPpBKRCw==:",
}


def with_headers(request: HttpRequest, **changes: str) -> HttpRequest:
    headers = dict(request.headers)
    headers.update({name.replace("_", "-"): value for name, value in changes.items()})
    return replace(request, headers=headers)


def rfc_key_for(keyid: str):
    return RFC_JWK if keyid == "test-key-ed25519" else None


# --- RFC 9421 B.2.6, byte for byte ----------------------------------------------------------


def test_the_rfc_key_pair_is_consistent():
    assert public_jwk(RFC_KEY)["x"] == RFC_KEY_X


def test_signature_base_matches_the_rfc():
    assert signature_base(TEST_REQUEST, B26_COVERED, B26_PARAMS) == B26_BASE.encode("ascii")


def test_signature_headers_match_the_rfc():
    headers = sign_request(
        TEST_REQUEST,
        RFC_KEY,
        covered=B26_COVERED,
        created=1618884473,
        keyid="test-key-ed25519",
        alg=None,
        label="sig-b26",
    )
    assert headers == B26_HEADERS


def test_the_rfc_signature_verifies():
    check = verify_request(
        with_headers(TEST_REQUEST, **B26_HEADERS), rfc_key_for, authority="example.com"
    )
    assert check.signature == "verified" and check.failure_reason is None
    assert check.keyid == "test-key-ed25519" and check.label == "sig-b26"
    assert check.params == {"created": 1618884473, "keyid": "test-key-ed25519"}


# --- Content-Digest (RFC 9530) ----------------------------------------------------------------


def test_content_digest_vectors():
    assert content_digest_matches(SHA512_DIGEST, BODY)  # RFC 9421 B.2
    rfc9530_b1 = "sha-256=:RK/0qy18MlBSVnWgjwz6lZEWjP/lF5HF9bvEF8FabDg=:"
    assert content_digest(BODY + b"\n") == rfc9530_b1
    assert content_digest(b"") == "sha-256=:47DEQpj8HBSa+/TImW+5JCeuQeRkm5NMpJWZG3hSuFU=:"


@pytest.mark.parametrize(
    "header",
    [
        SHA512_DIGEST.replace("WZDP", "XZDP"),  # wrong digest
        "md5=:AAAAAAAAAAAAAAAAAAAAAA==:",  # an algorithm we don't accept
        content_digest(BODY) + ", md5=:AAAAAAAAAAAAAAAAAAAAAA==:",  # one we can't check
        "not a digest",
        "",
    ],
)
def test_content_digest_mismatches(header):
    assert not content_digest_matches(header, BODY)


def test_a_tampered_body_no_longer_matches_its_digest():
    assert content_digest_matches(content_digest(BODY), BODY)
    assert not content_digest_matches(content_digest(BODY), b'{"hello": "w0rld"}')


# --- A KYA agent: Web Bot Auth style -----------------------------------------------------------

AGENT = synthetic_key("agent A0008")
AGENT_JWK = public_jwk(AGENT)
AGENT_REQUEST = HttpRequest(
    "POST",
    "https://bank.example/transfer?step=2",
    {"Content-Type": "application/json", "Content-Digest": content_digest(BODY)},
)
AGENT_COVERED = ("@method", "@authority", "@path", "@query", "content-digest")


BANK = "bank.example"


def agent_key_for(keyid: str):
    return AGENT_JWK if keyid == AGENT_JWK["kid"] else None


def signed(request: HttpRequest = AGENT_REQUEST, **options) -> HttpRequest:
    settings = dict(covered=AGENT_COVERED, created=1765400000, expires=1765400060)
    settings.update(nonce="n-0001", tag="web-bot-auth")
    settings.update(options)
    return with_headers(request, **sign_request(request, AGENT, **settings))


def test_an_agent_signature_verifies_and_reports_what_the_gateway_needs():
    check = verify_request(signed(), agent_key_for, authority=BANK)
    assert check.signature == "verified"
    assert check.keyid == AGENT_JWK["kid"]  # keyid defaults to the JWK thumbprint
    assert check.covered == AGENT_COVERED
    assert check.params == {
        "created": 1765400000,
        "expires": 1765400060,
        "nonce": "n-0001",
        "keyid": AGENT_JWK["kid"],
        "alg": "ed25519",
        "tag": "web-bot-auth",
    }


@pytest.mark.parametrize(
    "change",
    [
        dict(method="GET"),
        dict(url="https://bank.example/payee/add?step=2"),  # another path
        dict(url="https://attacker.example/transfer?step=2"),  # another host
        dict(url="https://bank.example:8443/transfer?step=2"),  # another port
        dict(url="https://bank.example/transfer?step=3"),  # another query
    ],
)
def test_changing_a_covered_part_of_the_request_fails(change):
    tampered = replace(signed(), **change)
    assert verify_request(tampered, agent_key_for, authority=BANK).failure_reason == "bad_signature"


def test_changing_a_covered_header_fails():
    tampered = with_headers(signed(), Content_Digest=content_digest(b"{}"))
    assert verify_request(tampered, agent_key_for, authority=BANK).failure_reason == "bad_signature"


def test_an_uncovered_header_is_not_protected():
    # Content-Type isn't covered, so changing it doesn't break the signature. That's why agents
    # cover content-digest: it protects the body, which is what matters.
    changed = with_headers(signed(), Content_Type="text/plain")
    assert verify_request(changed, agent_key_for, authority=BANK).signature == "verified"


def test_an_unsigned_request_is_absent_not_failed():
    check = verify_request(AGENT_REQUEST, agent_key_for, authority=BANK)
    assert check.signature == "absent" and check.failure_reason is None


def test_an_unregistered_key_is_unknown():
    check = verify_request(signed(), lambda keyid: None, authority=BANK)
    assert (check.signature, check.failure_reason) == ("failed", "unknown_key")
    assert check.keyid == AGENT_JWK["kid"]


def test_another_agents_key_does_not_verify():
    other = public_jwk(synthetic_key("agent A0666"))
    check = verify_request(signed(), lambda keyid: other, authority=BANK)
    assert check.failure_reason == "bad_signature"


@pytest.mark.parametrize(
    "request_",
    [
        with_headers(AGENT_REQUEST, Signature="sig1=:AAAA:"),  # Signature without its input
        with_headers(signed(), Signature_Input="sig1=nonsense"),
        signed(covered=("@authority", "@path")),  # leaves out @method
        signed(alg="rsa-pss-sha512"),
        signed(keyid=""),
        with_headers(signed(), signature="sig1=:AAAA:"),  # "Signature" twice, different casing
        replace(signed(), headers={**signed().headers, "Content-Digest": None}),
    ],
)
def test_unreadable_or_incomplete_signatures_are_malformed(request_):
    check = verify_request(request_, agent_key_for, authority=BANK)
    assert (check.signature, check.failure_reason) == ("failed", "malformed")


def test_two_signatures_need_a_label():
    first = signed()
    second = sign_request(AGENT_REQUEST, AGENT, covered=AGENT_COVERED, created=1, label="sig2")
    both = with_headers(
        first,
        Signature_Input=first.headers["Signature-Input"] + ", " + second["Signature-Input"],
        Signature=first.headers["Signature"] + ", " + second["Signature"],
    )
    assert verify_request(both, agent_key_for, authority=BANK).failure_reason == "malformed"
    assert verify_request(both, agent_key_for, label="sig2", authority=BANK).signature == "verified"


def test_signing_refuses_what_it_cannot_cover():
    with pytest.raises(ValueError):
        sign_request(AGENT_REQUEST, AGENT, covered=("@method", "@method"), created=1)
    with pytest.raises(ValueError):
        sign_request(AGENT_REQUEST, AGENT, covered=("x-missing",), created=1)
    with pytest.raises(ValueError):
        sign_request(AGENT_REQUEST, AGENT, covered=("Content-Type",), created=1)
    with pytest.raises(ValueError):
        sign_request(AGENT_REQUEST, AGENT, covered=("@method",), created=1, label="Bad Label")


# --- Derived components (RFC 9421 section 2.2) ---------------------------------------------


@pytest.mark.parametrize(
    "url, authority, path, query",
    [
        ("https://Bank.Example/Transfer", "bank.example", "/Transfer", "?"),
        ("https://bank.example:443/a?x=1", "bank.example", "/a", "?x=1"),  # default port dropped
        ("http://bank.example:80", "bank.example", "/", "?"),
        ("https://bank.example:8443/a%2Fb?q=%20", "bank.example:8443", "/a%2Fb", "?q=%20"),
        ("http://[::1]:8000/x", "[::1]:8000", "/x", "?"),
    ],
)
def test_derived_components(url, authority, path, query):
    request = HttpRequest("post", url)
    assert component_value(request, "@method") == "post"  # used as it is
    assert component_value(request, "@authority") == authority
    assert component_value(request, "@path") == path
    assert component_value(request, "@query") == query


# --- Found by the independent review --------------------------------------------------------


def test_a_signature_made_for_another_site_does_not_verify_here():
    # An agent's genuine signed request to another site, replayed to the bank with that site's
    # Host header. Everything about it is genuine except where it was meant to go.
    elsewhere = HttpRequest(
        "POST", "https://attacker.example/transfer?step=2", AGENT_REQUEST.headers
    )
    replayed = signed(elsewhere)
    assert verify_request(replayed, agent_key_for, authority="attacker.example").signature == (
        "verified"
    )
    check = verify_request(replayed, agent_key_for, authority=BANK)
    assert (check.signature, check.failure_reason) == ("failed", "bad_signature")


@pytest.mark.parametrize(
    "old, new",
    [
        ("created=1765400000", "created=1765400001"),
        ("expires=1765400060", "expires=1765400600"),
        ('nonce="n-0001"', 'nonce="n-0002"'),
        ('tag="web-bot-auth"', 'tag="web-bot-auth-2"'),
    ],
)
def test_changing_a_signature_parameter_fails(old, new):
    request_ = signed()
    tampered = with_headers(
        request_, Signature_Input=request_.headers["Signature-Input"].replace(old, new)
    )
    check = verify_request(tampered, agent_key_for, authority=BANK)
    assert check.failure_reason == "bad_signature"


@pytest.mark.parametrize(
    "old, new",
    [
        ("created=1765400000", 'created="1765400000"'),  # a time must be a whole number
        ('nonce="n-0001"', "nonce=1"),  # a nonce must be text
        ('tag="web-bot-auth"', 'tag="web-bot-auth";extra=1'),  # not an RFC 9421 parameter
        ('("@method"', '("@method" "@method"'),  # a component covered twice
        ('("@method" "@authority"', '( "@method"  "@authority"  "x-missing"'),  # absent header
        ("sig1=(", "sig2=("),  # the two headers name different signatures
    ],
)
def test_wrongly_typed_or_mismatched_signature_input_is_malformed(old, new):
    request_ = signed()
    text = request_.headers["Signature-Input"]
    assert old in text
    broken = with_headers(request_, Signature_Input=text.replace(old, new))
    check = verify_request(broken, agent_key_for, authority=BANK)
    assert (check.signature, check.failure_reason) == ("failed", "malformed")


def test_signing_refuses_wrongly_typed_parameters():
    with pytest.raises(ValueError):
        sign_request(AGENT_REQUEST, AGENT, covered=AGENT_COVERED, created="1765400000")
    with pytest.raises(ValueError):
        sign_request(AGENT_REQUEST, AGENT, covered=AGENT_COVERED, created=True)


def test_extra_spaces_in_signature_input_still_verify():
    # RFC 9421 3.2: the verifier re-serialises the parameters, so harmless spacing is fine.
    request_ = signed()
    spaced = request_.headers["Signature-Input"].replace("(", "(  ").replace('" "', '"   "')
    check = verify_request(
        with_headers(request_, Signature_Input=spaced), agent_key_for, authority=BANK
    )
    assert check.signature == "verified"


@pytest.mark.parametrize(
    "request_",
    [
        replace(signed(), headers={**signed().headers, "Content-Digest": 5}),
        replace(signed(), headers={**signed().headers, "content-digest": None, 7: "x"}),
        replace(signed(), headers=None),
        with_headers(signed(), Content_Digest=content_digest(BODY) + "\r\nX-Injected: 1"),
        replace(signed(), method="POST /transfer HTTP/1.1"),
    ],
)
def test_odd_requests_are_malformed_not_errors(request_):
    check = verify_request(request_, agent_key_for, authority=BANK)
    assert (check.signature, check.failure_reason) == ("failed", "malformed")


@pytest.mark.parametrize(
    "url",
    [
        "https://bank.example@attacker.example/transfer",  # user info: whose host is it?
        "https://bank.example\\@attacker.example/transfer",
        "https://ban\u212a.example/transfer",  # the Kelvin sign, which lower-cases to "k"
        "https://bank.example/transfer#step2",
        "https://bank.example/trans\nfer",  # Python's URL parser would silently drop this
        "https://bank.example/trans fer",
    ],
)
def test_urls_that_could_be_read_two_ways_are_refused(url):
    with pytest.raises(ValueError):
        component_value(HttpRequest("POST", url), "@authority")


def test_a_look_alike_header_name_is_not_the_header():
    request_ = HttpRequest("GET", "https://bank.example/", {"x-\u212aya": "1"})
    assert request_.header("x-kya") is None


def test_the_minimum_covered_components_can_only_grow():
    # A caller can demand more (content-digest for a body) but can't drop @method/@authority/@path.
    covers_body = signed()
    assert (
        verify_request(
            covers_body, agent_key_for, authority=BANK, also_required=("content-digest",)
        ).signature
        == "verified"
    )
    no_body = signed(covered=("@method", "@authority", "@path"))
    check = verify_request(
        no_body, agent_key_for, authority=BANK, also_required=("content-digest",)
    )
    assert check.failure_reason == "malformed"
    with pytest.raises(TypeError):
        verify_request(covers_body, agent_key_for, authority=BANK, required=())


def test_an_empty_digest_header_vouches_for_no_body() -> None:
    # Found by the 1.9 review: an empty header parsed to no digests, and "all of none" is True.
    assert not content_digest_matches("", b"")
    assert not content_digest_matches("", b"amount=1840")
