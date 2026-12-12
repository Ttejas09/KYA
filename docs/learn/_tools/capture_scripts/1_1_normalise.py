"""Book 1, chapter 1.1: normalise_payee_id on the goldens' payee ids, messy spellings and junk.

The books' own script: read-only, writes nothing. The ids come from the golden logs at the
pinned commit; the messy spellings are ours, made from those ids.
"""

import json
import sys
from pathlib import Path

from common.identifiers import normalise_payee_id

sys.stdout.reconfigure(encoding="utf-8")

found = set()
for log in sorted(Path("contracts/golden").glob("*/log.json")):
    for event in json.loads(log.read_text(encoding="utf-8")):
        if event["event_type"] == "transaction":
            found.add(event["transaction"]["payee_id"])
print(f"1) every payee id the goldens' payments use ({len(found)}): normalising changes nothing")
for payee in sorted(found):
    print(f"   {payee:34} unchanged: {normalise_payee_id(payee) == payee}")

MESSY = [
    " BBPS:CityPower/123 456 789 ",
    "UPI:BillPay-Help@OKFake",
    "acct:5010 0012-345678@fake0000123",
    "upi: Collector-77@OkFake ",
]
print("2) messy spellings of the same ids")
for payee in MESSY:
    print(f"   {payee!r:38} -> {normalise_payee_id(payee)}")

REFUSED = [
    "upi:billpay help@okfake",  # a space inside a UPI id
    "acct:50100012345678@FAKEO000123",  # the letter O where the IFSC needs a zero
    "acct:50100012345678@FAKE000012",  # a 10-character IFSC
    "billpay-help@okfake",  # no scheme
    "iban:DE89",  # a scheme we don't know
]
print("3) refused, never guessed at")
for payee in REFUSED:
    try:
        normalise_payee_id(payee)
        print(f"   {payee!r:38} -> accepted (unexpected)")
    except ValueError as error:
        print(f"   {payee!r:38} -> ValueError: {error}")
