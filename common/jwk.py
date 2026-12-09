"""Key ids: the JWK SHA-256 thumbprint of an Ed25519 public key (RFC 7638, RFC 8037).

Every key in KYA (customers' device keys, agents' signing keys) is named by its thumbprint,
as Web Bot Auth does (design p.14). It's a fingerprint: anyone holding the public key can
recompute it, so a key can't claim someone else's name.

How it's computed (RFC 7638):
1. Keep only the key's required members. For an Ed25519 key ("OKP" in JWK terms) that's
   crv, kty and x.
2. Write them as JSON with keys sorted and no spaces. That's our canonical form.
3. SHA-256 the bytes, then base64url-encode the 32-byte digest without padding (43 characters).
"""

from __future__ import annotations

import base64
import hashlib
from typing import Any

from common.canonical import canonical_bytes

_B64URL_ALPHABET = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")


def b64url(data: bytes) -> str:
    """Base64url without padding, as JOSE uses it."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64url_decode(text: str) -> bytes:
    """The strict reverse of b64url. Raises ValueError for anything else.

    Strict means: no padding, no stray characters, and only the one canonical spelling of each
    byte string. A lenient decoder would accept several spellings of the same signature, so a
    replayed signature could be re-spelled to look new.
    """
    if not isinstance(text, str) or not set(text) <= _B64URL_ALPHABET or len(text) % 4 == 1:
        raise ValueError("not unpadded base64url text")
    data = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    if b64url(data) != text:
        raise ValueError("not the canonical base64url spelling of its bytes")
    return data


def jwk_thumbprint(jwk: dict[str, Any]) -> str:
    """RFC 7638 thumbprint of an Ed25519 public key in JWK form."""
    if jwk.get("kty") != "OKP" or jwk.get("crv") != "Ed25519":
        raise ValueError("only Ed25519 keys (kty 'OKP', crv 'Ed25519') are used in KYA")
    required_members = {"crv": jwk["crv"], "kty": jwk["kty"], "x": jwk["x"]}
    return b64url(hashlib.sha256(canonical_bytes(required_members)).digest())
