"""The KYA-Mandate header (PLAN 1.7): the mandate arrives exactly as sent, or as "unreadable"."""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

import pytest

from common.contracts import mandate_problems
from common.ed25519 import mandate_signature_valid, public_jwk, synthetic_key
from common.jwk import b64url
from common.mandate_header import (
    MAX_HEADER_LENGTH,
    MAX_NESTING,
    UNREADABLE,
    encode_mandate_header,
    read_mandate_headers,
)

EXAMPLE_MANDATE = Path(__file__).resolve().parents[2] / "contracts/examples/mandate.example.json"


def example() -> dict[str, Any]:
    return json.loads(EXAMPLE_MANDATE.read_text(encoding="utf-8"))


def header_for(raw: bytes) -> list[str]:
    """One header carrying these raw bytes, encoded the way an agent would."""
    return [b64url(raw)]


def test_the_mandate_arrives_exactly_as_sent_and_still_verifies() -> None:
    mandate = example()
    received = read_mandate_headers([encode_mandate_header(mandate)])
    assert received == mandate
    # Exactness is what matters: the customer's signature must survive the trip.
    c0042 = public_jwk(synthetic_key("principal C0042"))
    assert mandate_signature_valid(received, c0042)


def test_rupees_and_hindi_travel_in_a_plain_ascii_header() -> None:
    mandate = {**example(), "purpose_text": "बिजली का बिल, ₹5,000 तक"}
    value = encode_mandate_header(mandate)
    assert value.isascii()
    assert set(value) <= set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")
    assert read_mandate_headers([value]) == mandate


def test_no_header_means_no_mandate() -> None:
    assert read_mandate_headers([]) is None


def test_two_mandates_on_one_request_are_never_picked_between() -> None:
    one = encode_mandate_header(example())
    other = encode_mandate_header({**example(), "max_amount_per_txn": 50000})
    assert read_mandate_headers([one, other]) == {UNREADABLE: "several"}


def test_a_forged_mandate_is_passed_on_unjudged() -> None:
    # The header's job is transport. Judging is the authority lane's (PLAN 2.9), which needs
    # to SEE the forgery to block it.
    forged = {"max_amount_per_txn": 5000.5, "signature": "made-up", "extra": [1, {"x": None}]}
    assert read_mandate_headers([encode_mandate_header(forged)]) == forged


def nested(levels: int) -> bytes:
    """A JSON object whose lists nest so that the whole value is `levels` levels deep."""
    return ('{"a":' + "[" * (levels - 1) + "]" * (levels - 1) + "}").encode()


@pytest.mark.parametrize(
    ("values", "reason"),
    [
        (["A" * (MAX_HEADER_LENGTH + 1)], "too_large"),
        (["not base64!"], "not_base64url"),
        ([b64url(b"{}") + "="], "not_base64url"),  # padding: not the one canonical spelling
        ([""], "not_json"),  # an empty header presents nothing readable
        (header_for(b"not json"), "not_json"),
        (header_for(b'{"a": "\xff\xfe"}'), "not_json"),  # not UTF-8
        (header_for(b'{"max_amount_per_txn": NaN}'), "not_json"),
        (header_for(b'{"max_amount_per_txn": Infinity}'), "not_json"),
        # Found by the independent review: Python reads these, but strict JSON can't hold them,
        # so the log could no longer be sent to the scorer (see send_to_scorer below).
        (header_for(b'{"max_amount_per_txn": 1e400}'), "not_json"),  # too big: infinity
        (header_for(b'{"max_amount_per_txn": -1e400}'), "not_json"),
        (header_for(b'{"purpose_text": "\\ud800"}'), "not_json"),  # half a UTF-16 pair
        (header_for(b'{"\\ud800": 1}'), "not_json"),  # ...also as a name
        (header_for(b'{"max_amount_per_txn": 999999, "max_amount_per_txn": 5000}'), "not_json"),
        (header_for(b'{"a": {"b": 1, "b": 2}}'), "not_json"),  # a name used twice, nested
        (header_for(b'{"n": ' + b"9" * 5000 + b"}"), "not_json"),  # a 5,000-digit number
        (header_for(b"[1, 2]"), "not_an_object"),
        (header_for(b'"a mandate"'), "not_an_object"),
        (header_for(b"null"), "not_an_object"),
        (header_for(nested(MAX_NESTING + 1)), "too_deep"),
        (header_for(nested(4000)), "too_deep"),  # deeper than the JSON reader itself allows
    ],
)
def test_an_unreadable_header_is_recorded_with_its_reason(values: list[str], reason: str) -> None:
    received = read_mandate_headers(values)
    assert received == {UNREADABLE: reason}
    # The stand-in is not a well-formed mandate, so the authority lane will block the payment.
    assert mandate_problems(received) != []


def test_nesting_up_to_the_limit_is_kept() -> None:
    assert read_mandate_headers(header_for(nested(MAX_NESTING))) == json.loads(nested(MAX_NESTING))


def test_a_realistic_worst_case_mandate_fits_in_the_header() -> None:
    # 50 bound payees as long as real ones get, 50 categories and a 200-character Hindi purpose.
    mandate = example()
    mandate["allowed_payees"] = [
        f"acct:{n:018d}@FAKE0{n:06d}" if n % 2 else f"bbps:metropolitan-gas-co/{n:020d}"
        for n in range(50)
    ]
    mandate["allowed_merchant_categories"] = [
        "category_" + "".join(chr(97 + int(d)) for d in f"{n:02d}") + "_household_goods"
        for n in range(50)
    ]
    mandate["permitted_actions"] = ["transfer", "merchant_payment", "bill_payment"]
    mandate["purpose_text"] = "बिजली" * 40
    # Still well formed. Its signature no longer matches, but that doesn't change its size.
    assert mandate_problems(mandate) == []
    assert len(encode_mandate_header(mandate)) < MAX_HEADER_LENGTH


def send_to_scorer(value: Any) -> bytes:
    """What the bank does with a session log: strict JSON in UTF-8, as httpx sends json=."""
    return json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")


def test_random_junk_never_crashes_the_reader_or_the_scorer_call() -> None:
    # Whatever an agent sends, the result must always be loggable AND sendable to the scorer:
    # one unsendable value would leave every later payment in the visit unscored.
    rng = random.Random(1709)
    alphabet = 'ABCabc012-_=+/!{}[]":, \t'
    pieces = [b'{"a":', b"1e400", b'"\\ud800"', b"NaN", b"[", b"]", b"}", b",", b'"b":', b"-0.5"]
    for _ in range(2000):
        junk = "".join(rng.choice(alphabet) for _ in range(rng.randrange(0, 60)))
        raw = rng.randbytes(rng.randrange(0, 40))
        tricky = b"".join(rng.choice(pieces) for _ in range(rng.randrange(1, 12)))
        for values in ([junk], header_for(raw), header_for(tricky)):
            received = read_mandate_headers(values)
            assert isinstance(received, dict)
            send_to_scorer(received)
