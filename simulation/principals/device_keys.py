"""Customers' device keys: the keys that sign mandates (design p.11, checked on p.14-15).

How it works in a real bank:
1. When a customer sets up the bank's app on a phone, the phone makes an Ed25519 key pair.
2. The private half never leaves the phone. The public half goes to the bank, which stores it
   against the customer with the time it was added (state store item 1, STATE_STORE.md).
3. When the customer grants an agent a mandate, the phone signs it with the private half
   (simulation/mandates/issue.py).
4. When a payment arrives with that mandate, the authority lane checks the signature with the
   stored public half. A bad signature means block (design p.15).

In the simulation, a synthetic customer's key is derived from a public label, so every laptop
makes the same keys and the same signed mandates (docs/decisions/signatures-and-keys.md):

    device 1, the customer's first phone   "principal C0042"            (the label used since 1.1)
    device 2, 3, ... (a new phone)         "principal C0042 device 2"

A customer can have several devices so that a lost phone can be revoked: its record gets a
revoked_at time, and from then on the authority lane (PLAN 2.9) stops trusting that key, while
the customer's new phone keeps working.
"""

from __future__ import annotations

import re
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from common.ed25519 import public_jwk, synthetic_key

# The contract's identifier rule (the `id` pattern in contracts/event.base.schema.json; a test
# checks the two agree). It allows no spaces, and that matters here: without the check, customer
# "C0042 device 2" would get the label "principal C0042 device 2", which is device 2 of C0042.
_PRINCIPAL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")


def _key_label(principal_id: str, device: int) -> str:
    """The public label a synthetic device key is derived from."""
    if not isinstance(principal_id, str) or not _PRINCIPAL_ID.fullmatch(principal_id):
        raise ValueError(f"not a customer id: {principal_id!r}")
    # bool is a kind of int in Python, so True would otherwise count as device 1.
    if isinstance(device, bool) or not isinstance(device, int) or device < 1:
        raise ValueError(f"device numbers start at 1, got {device!r}")
    # Device 1 keeps the plain label from step 1.1, so mandates signed back then (the example
    # mandate, the goldens) still verify with the customer's first device key.
    if device == 1:
        return f"principal {principal_id}"
    return f"principal {principal_id} device {device}"


def device_key(principal_id: str, device: int = 1) -> Ed25519PrivateKey:
    """The private key on one of a synthetic customer's phones. Only the phone holds this."""
    return synthetic_key(_key_label(principal_id, device))


def device_key_id(principal_id: str, device: int = 1) -> str:
    """The key's id: the thumbprint a mandate's principal_key_id names (RFC 7638)."""
    return public_jwk(device_key(principal_id, device))["kid"]


def device_key_record(
    principal_id: str, device: int, added_at: int, revoked_at: int | None = None
) -> dict[str, Any]:
    """What the bank stores for one device key (state store item 1): the public half only.

    The times are milliseconds since 1970, like event timestamps, so a point-in-time view can
    answer "was this key trusted at the moment of the payment?" (STATE_STORE.md).
    """
    # A key can only be revoked after it was added; anything else is a mistake in the seed data.
    if revoked_at is not None and revoked_at <= added_at:
        raise ValueError("a device key is revoked after it was added, never before")
    return {
        "principal_id": principal_id,
        "device": device,
        "key": public_jwk(device_key(principal_id, device)),  # kty, crv, x and kid; never "d"
        "added_at": added_at,
        "revoked_at": revoked_at,
    }
