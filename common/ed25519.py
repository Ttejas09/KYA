"""Ed25519 keys and signatures, and signing mandates (design p.11, p.14).

Ed25519 is the signature scheme for both proofs in KYA:
- the customer's device key signs each mandate (p.11); the authority lane checks it (p.15);
- each agent's key signs its HTTP requests (p.14), through common/http_signatures.py.

Ed25519 signatures are deterministic: the same key and message always give the same 64 bytes.
That's why the RFC test vectors can pin exact signatures, and why the golden files don't change
from one build to the next.

Synthetic keys. Synthetic customers and agents need fixed keys, so every laptop builds the same
signed mandates (AGENTS.md invariant 9). A synthetic key's 32-byte seed is the SHA-256 of a
public label, such as "KYA test key: principal C0042". Anyone can rebuild it, which is the
point: these are test fixtures, never secrets. A real customer's key would be made at random on
their own device, and its private half would never leave it.
"""

from __future__ import annotations

import hashlib
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from common.canonical import mandate_signing_bytes
from common.jwk import b64url, b64url_decode, jwk_thumbprint

SYNTHETIC_KEY_PREFIX = "KYA test key: "
PUBLIC_KEY_LENGTH = 43  # 32 bytes in base64url without padding
SIGNATURE_LENGTH = 86  # 64 bytes in base64url without padding

# Weak public keys. A public key is a point on the curve, written as its y coordinate (below
# FIELD_PRIME) plus one sign bit for x. Eight points have "small order": adding one to itself
# at most 8 times gives the neutral point. A small-order key makes a trivial signature verify
# over ANY message, so "verified" would prove nothing. Those eight points have only these five y
# values; tests/test_ed25519.py recomputes each from the curve equation (RFC 8032 constants).
FIELD_PRIME = 2**255 - 19
_ORDER_8_Y = 0x7A03AC9277FDC74EC6CC392CFA53202A0F67100D760B3CBA4FD84D3D706A17C7
SMALL_ORDER_Y = frozenset({0, 1, FIELD_PRIME - 1, _ORDER_8_Y, FIELD_PRIME - _ORDER_8_Y})


def private_key_from_seed(seed: bytes) -> Ed25519PrivateKey:
    """An Ed25519 private key from its 32-byte seed (what RFC 8032 calls the secret key)."""
    if len(seed) != 32:
        raise ValueError("an Ed25519 seed is exactly 32 bytes")
    return Ed25519PrivateKey.from_private_bytes(seed)


def synthetic_key(label: str) -> Ed25519PrivateKey:
    """The fixed key of a synthetic customer or agent, e.g. synthetic_key("principal C0042")."""
    seed = hashlib.sha256((SYNTHETIC_KEY_PREFIX + label).encode("utf-8")).digest()
    return private_key_from_seed(seed)


def public_jwk(key: Ed25519PrivateKey | Ed25519PublicKey) -> dict[str, str]:
    """The public half as a JWK, with its thumbprint as "kid" (the agent-card form)."""
    public = key.public_key() if isinstance(key, Ed25519PrivateKey) else key
    jwk = {"kty": "OKP", "crv": "Ed25519", "x": b64url(public.public_bytes_raw())}
    jwk["kid"] = jwk_thumbprint(jwk)
    return jwk


def public_key_from_jwk(jwk: dict[str, Any]) -> Ed25519PublicKey:
    """Read an Ed25519 public JWK. Raises ValueError for anything else, and for weak keys."""
    if not isinstance(jwk, dict) or jwk.get("kty") != "OKP" or jwk.get("crv") != "Ed25519":
        raise ValueError("not an Ed25519 public key (kty 'OKP', crv 'Ed25519')")
    if "d" in jwk:
        raise ValueError("this JWK holds a private key; only public keys belong here")
    x = jwk.get("x")
    if not isinstance(x, str) or len(x) != PUBLIC_KEY_LENGTH:
        raise ValueError("an Ed25519 public key is 43 characters of base64url")
    raw = b64url_decode(x)
    y = int.from_bytes(raw, "little") & ((1 << 255) - 1)  # the top bit is x's sign
    if y >= FIELD_PRIME or y in SMALL_ORDER_Y:
        raise ValueError("a weak or non-canonical public key")
    return Ed25519PublicKey.from_public_bytes(raw)


def _require_bytes(message: bytes) -> None:
    # Text would have to be encoded first, and the signer and verifier could pick different
    # encodings. Passing text is a programming mistake, so it fails loudly.
    if not isinstance(message, bytes):
        raise TypeError("Ed25519 signs bytes; encode text first")


def sign(private_key: Ed25519PrivateKey, message: bytes) -> str:
    """The signature over the message, as 86 characters of base64url."""
    _require_bytes(message)
    return b64url(private_key.sign(message))


def verify(jwk: dict[str, Any], message: bytes, signature: str) -> bool:
    """True only for a genuine signature by this key over exactly these bytes.

    A malformed key or signature (wrong length, stray characters, a weak key) counts as "not
    verified" rather than an error: a check that crashes must never be mistaken for one that
    passed (AGENTS.md invariant 4). Lengths are checked before decoding, so a huge input costs
    nothing (invariant 11).
    """
    _require_bytes(message)
    if not isinstance(signature, str) or len(signature) != SIGNATURE_LENGTH:
        return False
    try:
        public_key = public_key_from_jwk(jwk)
        raw_signature = b64url_decode(signature)
    except ValueError:
        return False
    try:
        public_key.verify(raw_signature, message)
    except InvalidSignature:
        return False
    return True


def sign_mandate(mandate: dict[str, Any], private_key: Ed25519PrivateKey) -> dict[str, Any]:
    """A signed copy of the mandate, naming the signing key in principal_key_id.

    The device fills in its own key id when the mandate has none, so the id is signed too. A
    mandate that already names a different key is refused rather than silently renamed.
    """
    key_id = public_jwk(private_key)["kid"]
    if mandate.get("principal_key_id") not in (None, key_id):
        raise ValueError("this mandate names a different signing key")
    signed = dict(mandate)
    signed["principal_key_id"] = key_id
    signed["signature"] = sign(private_key, mandate_signing_bytes(signed))
    return signed


def mandate_signature_valid(mandate: dict[str, Any], principal_jwk: dict[str, Any]) -> bool:
    """Does the mandate carry a genuine signature by this key of the principal? (p.14-15)

    The mandate names its signing key (principal_key_id), and the caller looks that key up
    among the principal's device keys. A key that isn't the one named fails, as does a mandate
    that can't be turned into signed bytes (a forged decimal amount, or nesting so deep it
    exhausts Python's recursion limit).

    The caller must look the key up among the keys of the session's own customer, never by the
    mandate's principal_id alone, and must pass the mandate exactly as it arrived (a round trip
    through a model that drops null fields would break genuine signatures).
    """
    try:
        if mandate.get("principal_key_id") != jwk_thumbprint(principal_jwk):
            return False
        message = mandate_signing_bytes(mandate)
    except (AttributeError, KeyError, RecursionError, TypeError, ValueError):
        return False
    return verify(principal_jwk, message, mandate.get("signature"))
