"""Book 1, primers: what a small-order public key does to Ed25519, with and without our checks.

The books' own script: read-only, not project code. A small-order key is a curve point anyone can
write down, so nothing secret is involved. For each of the five y values our code refuses
(common/ed25519.py SMALL_ORDER_Y), it tries one trivial signature (R = the neutral point, S = 0)
on 64 different messages: first with the cryptography library alone, then with our verify().
"""

import sys

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from common.ed25519 import FIELD_PRIME, SMALL_ORDER_Y, public_key_from_jwk, verify
from common.jwk import b64url

sys.stdout.reconfigure(encoding="utf-8")
TRIVIAL = (1).to_bytes(32, "little") + bytes(32)  # R = the neutral point (y = 1), S = 0
MESSAGES = [f"pay the attacker {n}".encode() for n in range(64)]
Y8 = max(y for y in SMALL_ORDER_Y if 1 < y < FIELD_PRIME - 1)  # as named in chapter 1.1
NAMES = {1: "y = 1", FIELD_PRIME - 1: "y = p - 1", 0: "y = 0", FIELD_PRIME - Y8: "y = p - Y8"}
NAMES[Y8] = "y = Y8"

print(f"one trivial signature, {len(MESSAGES)} messages, five weak public keys")
print(f"{'key':11} {'starts':14} {'library alone':>14} {'our verify()':>13}")
for y in NAMES:
    raw = y.to_bytes(32, "little")
    library_key = Ed25519PublicKey.from_public_bytes(raw)  # the library takes the key
    library = 0
    for message in MESSAGES:
        try:
            library_key.verify(TRIVIAL, message)
            library += 1
        except InvalidSignature:
            pass
    jwk = {"kty": "OKP", "crv": "Ed25519", "x": b64url(raw)}
    ours = sum(verify(jwk, message, b64url(TRIVIAL)) for message in MESSAGES)
    start = "0x" + y.to_bytes(32, "big").hex()[:10]
    print(f"{NAMES[y]:11} {start:14} {library:>8} of 64 {ours:>7} of 64")

try:
    public_key_from_jwk({"kty": "OKP", "crv": "Ed25519", "x": b64url((1).to_bytes(32, "little"))})
except ValueError as error:
    print(f"our public_key_from_jwk on y = 1: ValueError: {error}")
