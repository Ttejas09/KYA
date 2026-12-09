"""Key ids: JWK SHA-256 thumbprints (common/jwk.py, RFC 7638 / RFC 8037)."""

from __future__ import annotations

import pytest

from common.jwk import jwk_thumbprint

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
