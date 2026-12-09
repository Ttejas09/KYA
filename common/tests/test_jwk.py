"""Key ids: JWK SHA-256 thumbprints (common/jwk.py, RFC 7638 / RFC 8037)."""

from __future__ import annotations

import pytest

from common.jwk import b64url, b64url_decode, jwk_thumbprint

# The worked example published in RFC 8037, Appendix A.2 and A.3: an independent check.
RFC8037_PUBLIC_KEY = {
    "kty": "OKP",
    "crv": "Ed25519",
    "x": "11qYAYKxCrfVS_7TyWQHOg7hcvPapiMlrwIaaPcHURo",
}
RFC8037_THUMBPRINT = "kPrK_qmxVWaYVA9wwBF6Iuo3vVzz7TxHCTwXBygrS4k"


def test_matches_the_rfc_8037_worked_example():
    assert jwk_thumbprint(RFC8037_PUBLIC_KEY) == RFC8037_THUMBPRINT


def test_extra_members_do_not_change_the_thumbprint():
    # Only crv, kty and x count, so adding kid or use can't change a key's name.
    decorated = dict(RFC8037_PUBLIC_KEY, kid="anything", use="sig")
    assert jwk_thumbprint(decorated) == RFC8037_THUMBPRINT


def test_a_different_key_gets_a_different_thumbprint():
    other = dict(RFC8037_PUBLIC_KEY, x="A" * 43)
    assert jwk_thumbprint(other) != RFC8037_THUMBPRINT


@pytest.mark.parametrize(
    "key", [{"kty": "RSA", "n": "x", "e": "AQAB"}, {"kty": "OKP", "crv": "X25519", "x": "A" * 43}]
)
def test_only_ed25519_keys_are_accepted(key):
    with pytest.raises(ValueError):
        jwk_thumbprint(key)


# --- Strict base64url decoding (used for keys and signatures) ------------------------------


@pytest.mark.parametrize("data", [b"", b"\x00", b"\xff\xfe", bytes(range(32)), bytes(range(64))])
def test_decoding_reverses_encoding(data):
    assert b64url_decode(b64url(data)) == data


@pytest.mark.parametrize(
    "text",
    [
        "AA==",  # padding
        "AB",  # same byte as "AA" but with unused bits set: a second spelling
        "A",  # no byte string encodes to one character
        "a+b/",  # standard base64, not base64url
        "AA A",  # space
        None,
        b"AA",
    ],
)
def test_decoding_refuses_anything_but_the_one_canonical_spelling(text):
    with pytest.raises(ValueError):
        b64url_decode(text)
