"""The exact bytes that get signed (design p.11: "signed ... over its canonical form").

Why this exists: the same JSON object can be written many ways, e.g. {"a":1,"b":2} or
{ "b": 2, "a": 1 }. A signature covers bytes, not meaning, so the signer and the verifier
must turn the same object into exactly the same bytes.

Our canonical form is RFC 8785, the JSON Canonicalization Scheme. Signed objects contain only
strings, whole numbers, true/false/null, lists and objects with plain-ASCII keys. They never
contain decimal numbers, which different programs print differently. For that subset,
RFC 8785 comes down to three rules: keys sorted, no spaces, UTF-8.
"""

from __future__ import annotations

import json
from typing import Any

# The largest whole number every JSON reader handles exactly (2**53 - 1).
MAX_SAFE_INTEGER = 9_007_199_254_740_991

# A label in front of the bytes, so a mandate signature can never be reused as a signature
# for anything else (for example, a signed HTTP request).
MANDATE_LABEL = b"KYA-MANDATE-v1\n"


def check_signable(value: Any, path: str = "$") -> None:
    """Raise ValueError/TypeError if the value contains anything we refuse to sign."""
    if value is None or isinstance(value, (bool, str)):
        return
    if isinstance(value, int):
        if abs(value) > MAX_SAFE_INTEGER:
            raise ValueError(f"{path}: {value} is too large to sign safely")
        return
    if isinstance(value, float):
        raise ValueError(f"{path}: decimal numbers can't be signed; use whole rupees")
    if isinstance(value, list):
        for index, item in enumerate(value):
            check_signable(item, f"{path}[{index}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str) or not key.isascii():
                raise ValueError(f"{path}: key {key!r} must be plain-ASCII text")
            check_signable(item, f"{path}.{key}")
        return
    raise TypeError(f"{path}: a {type(value).__name__} can't be signed")


def canonical_bytes(value: Any) -> bytes:
    """The one true byte form of a JSON value: keys sorted, no spaces, UTF-8."""
    check_signable(value)
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return text.encode("utf-8")


def mandate_signing_bytes(mandate: dict[str, Any]) -> bytes:
    """What the customer's device key signs: the label, then the mandate without its signature."""
    unsigned = {field: value for field, value in mandate.items() if field != "signature"}
    return MANDATE_LABEL + canonical_bytes(unsigned)
