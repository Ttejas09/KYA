"""Book 1, chapter 1.7: the KYA-Mandate header, written and read by our own functions.

The books' own script. It issues the running story's mandate with our issuer (C0101 to
agent A0007, golden G02's terms, with the seed and time the command line uses for
--seed 7), writes it into a header with encode_mandate_header() and reads it back with
read_mandate_headers(), the function the bank calls when it logs a payment. Then it hands
the reader one bad header for each way of being unreadable. Last, it measures two sizes:
the "realistic worst case" built exactly as common/tests/test_mandate_header.py builds it,
and the schema-legal mandate the issuer refuses, built as
simulation/tests/test_issue_mandate.py builds it. Nothing is written anywhere.
"""

import base64
import json
import random
import sys
from dataclasses import replace
from pathlib import Path

from common.mandate_header import MAX_HEADER_LENGTH, encode_mandate_header, read_mandate_headers
from simulation.mandates.issue import MandateTerms, issue_mandate
from simulation.registry.agent_keys import agent_key_id
from simulation.registry.roster import india_time_ms, seed_registry

sys.stdout.reconfigure(encoding="utf-8")
ISSUED = india_time_ms("2026-10-25 10:00")
TERMS = MandateTerms(
    agent_id="A0007",
    agent_key_thumbprint=agent_key_id("A0007"),
    purpose_code="utility_bill",
    purpose_text="Pay my CityPower bill",
    permitted_actions=["bill_payment"],
    max_amount_per_txn=5000,
    max_total_per_period=5000,
    period="month",
    max_txn_per_day=1,
    allowed_merchant_categories=["utilities"],
    allowed_payees=["bbps:citypower/123456789"],
    valid_from=ISSUED,
    expires_at=ISSUED + 30 * 86_400_000,
    step_up_above=3000,
)
registry = seed_registry()
rng = random.Random("kya-mandate:7:C0101:1:A0007")  # what `mandate issue --seed 7` mixes
mandate = issue_mandate("C0101", TERMS, issued_at=ISSUED, registry=registry, rng=rng)
value = encode_mandate_header(mandate)
print(f"header length {len(value):,} characters (cap {MAX_HEADER_LENGTH:,})")
print(f"KYA-Mandate: {value[:60]}...")
print("read back equal to what was sent:", read_mandate_headers([value]) == mandate)
print()


def raw(text: bytes) -> str:
    return base64.urlsafe_b64encode(text).rstrip(b"=").decode()


bad = {
    "no header at all": [],
    "two headers": [value, value],
    "12,289 characters": ["A" * (MAX_HEADER_LENGTH + 1)],
    "not base64url": ["not base64!"],
    "not JSON": [raw(b"not json")],
    "a name used twice": [raw(b'{"max_amount_per_txn": 999999, "max_amount_per_txn": 5000}')],
    "1e400": [raw(b'{"max_amount_per_txn": 1e400}')],
    "half a UTF-16 pair": [raw(b'{"purpose_text": "\\ud800"}')],
    "a list": [raw(b"[1, 2]")],
    "nested 9 deep": [raw(b'{"a":' + b"[" * 8 + b"]" * 8 + b"}")],
}
for what, values in bad.items():
    print(f"{what:20} -> {read_mandate_headers(values)}")
print()

example = json.loads(Path("contracts/examples/mandate.example.json").read_text("utf-8"))
worst = dict(
    example,
    allowed_payees=[
        f"acct:{n:018d}@FAKE0{n:06d}" if n % 2 else f"bbps:metropolitan-gas-co/{n:020d}"
        for n in range(50)
    ],
    allowed_merchant_categories=[
        "category_" + "".join(chr(97 + int(d)) for d in f"{n:02d}") + "_household_goods"
        for n in range(50)
    ],
    permitted_actions=["transfer", "merchant_payment", "bill_payment"],
    purpose_text="बिजली" * 40,
)
print(f"realistic worst case (as the header test builds it): {len(encode_mandate_header(worst)):,}")
too_big = replace(
    TERMS,
    permitted_actions=["transfer", "merchant_payment"],
    allowed_payees=[f"upi:{n:03d}{'a' * 146}@okfake" for n in range(50)],
    allowed_merchant_categories=[
        f"category_{chr(97 + n // 26)}{chr(97 + n % 26)}_{'x' * 27}" for n in range(50)
    ],
    purpose_text="ब" * 200,
)
try:
    issue_mandate("C0101", too_big, issued_at=ISSUED, registry=registry)
except ValueError as error:
    print("schema-legal, too big:", str(error).split(". ")[0])
