"""How an agent hands its mandate to the bank: the KYA-Mandate request header (PLAN 1.7).

The design says the mandate is "attached to transactions" (p.9-10) but not how it travels. The
lead chose a request header (docs/decisions/mandate-header.md):

    KYA-Mandate: <base64url, without padding, of the mandate's JSON in UTF-8>

How it flows:
1. The agent sends the header with its requests (simplest: on every request of the visit).
   Every agent framework can add a header (a browser's extra-headers setting, or httpx), and the
   bank's pages stay exactly the same, so behaviour data isn't affected.
2. When the bank logs a payment (a transaction event), it reads the header with
   read_mandate_headers() and copies the mandate into the event's agent_mandate field exactly as
   presented, without judging it. Judging it is the authority lane's job (PLAN 2.9): a forged or
   broken mandate must still reach the log, or the scorer could never block it (MANDATE.md).

Why base64url: a header must be plain ASCII, while a purpose text may hold ₹ or Hindi.

A header that can't be read as one JSON object is still recorded, as a stand-in object that
says why, e.g. {"unreadable_mandate": "not_json"}. It isn't a well-formed mandate, so the
authority lane blocks the payment as MANDATE_MALFORMED. An unreadable mandate is never dropped
(that would turn "a broken mandate" into "no mandate", which is only a step-up) and never refused
with an error (that would keep the attempt out of the log).
"""

from __future__ import annotations

import json
from typing import Any

from common.jwk import b64url, b64url_decode

MANDATE_HEADER = "KYA-Mandate"

# Bounded input (AGENTS.md invariant 11). A typical mandate is about 1,000 characters in this
# header; a realistic worst case (50 bound payees, 50 categories, a 200-character Hindi purpose)
# is about 6,800, and a test builds it. The cap leaves room above that, and stays below 16 KiB,
# where the bank's web server (uvicorn, through h11) may start refusing a request's headers. Our
# own cap is the real bound: h11 enforces its limit only while headers arrive in pieces, so on a
# live check a 17,000-character header got through (and was logged as too_large).
MAX_HEADER_LENGTH = 12_288

# A genuine mandate nests two levels: the object, then its lists of strings. Deeper JSON is never
# a mandate, and refusing it keeps every later step (the log writer, the authority lane) far
# from Python's recursion limit.
MAX_NESTING = 8

UNREADABLE = "unreadable_mandate"


def encode_mandate_header(mandate: dict[str, Any]) -> str:
    """The header value an agent sends: its mandate as base64url of compact UTF-8 JSON."""
    text = json.dumps(mandate, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return b64url(text.encode("utf-8"))


def read_mandate_headers(values: list[str]) -> dict[str, Any] | None:
    """The mandate a request presents in its KYA-Mandate header(s), exactly as it was sent.

    `values` is every KYA-Mandate header on the request (Starlette: headers.getlist).
    - No header: None, meaning no mandate was presented.
    - One readable JSON object: that object, unchanged, even if it's forged or nonsense.
    - Anything else: {"unreadable_mandate": <reason>}.
    Never raises, so a hostile header can't crash the payment handler.
    """
    if not values:
        return None
    # Two mandates on one request: never pick one, because two parts of the bank (the gateway
    # and the log) could pick different ones.
    if len(values) > 1:
        return {UNREADABLE: "several"}
    return _read_one(values[0])


def _read_one(value: str) -> dict[str, Any]:
    # The length is checked first, so a huge header costs nothing to refuse.
    if len(value) > MAX_HEADER_LENGTH:
        return {UNREADABLE: "too_large"}

    # Step 1: base64url back to bytes. The decoder is strict (one spelling per byte string).
    try:
        raw = b64url_decode(value)
    except ValueError:
        return {UNREADABLE: "not_base64url"}

    # Step 2: bytes to JSON. A name used twice in one object is refused as it's read: which copy
    # counts would depend on the reader, so two readers could see two different mandates.
    try:
        mandate = json.loads(raw.decode("utf-8"), object_pairs_hook=_object_with_unique_names)
    except RecursionError:  # nesting so deep the JSON reader itself gives up
        return {UNREADABLE: "too_deep"}
    except ValueError:  # also covers bad UTF-8 and numbers with thousands of digits
        return {UNREADABLE: "not_json"}

    # Step 3: a mandate is one JSON object (contracts/mandate.schema.json), and never deep.
    if not isinstance(mandate, dict):
        return {UNREADABLE: "not_an_object"}
    if _nests_deeper_than(mandate, MAX_NESTING):
        return {UNREADABLE: "too_deep"}

    # Step 4: it must also be STRICT JSON, the kind RFC 8785 (our canonical form) builds on
    # (I-JSON, RFC 7493). Python's reader is lenient: it turns NaN, Infinity and 1e400 into
    # non-finite numbers, and keeps text holding half a UTF-16 pair (a lone surrogate, written
    # "\ud800"). Neither can be written back as strict JSON in UTF-8, so the log holding them
    # couldn't be sent to the scorer, and every payment for the rest of the visit would go
    # unscored (step-up as "degraded") instead of being blocked. So they are refused here.
    try:
        json.dumps(mandate, ensure_ascii=False, allow_nan=False).encode("utf-8")
    except ValueError:  # UnicodeEncodeError, from a lone surrogate, is a ValueError too
        return {UNREADABLE: "not_json"}
    return mandate


def _object_with_unique_names(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    names = [name for name, _ in pairs]
    if len(set(names)) != len(names):
        raise ValueError("a name is used twice in one object")
    return dict(pairs)


def _nests_deeper_than(value: Any, limit: int) -> bool:
    """Do lists and objects nest more than `limit` levels? Checked with a loop, not recursion."""
    waiting: list[tuple[Any, int]] = [(value, 1)]
    while waiting:
        item, depth = waiting.pop()
        if isinstance(item, dict):
            children = list(item.values())
        elif isinstance(item, list):
            children = item
        else:
            continue  # text, numbers, true, false and null don't nest
        if depth > limit:
            return True
        waiting.extend((child, depth + 1) for child in children)
    return False
