"""Book 0, chapter 0.3: a limit written as 5000.0 is well formed, yet can't be put in signed form.

The books' own script, read-only. JSON Schema counts 5000.0 as an integer, so the format check
passes; our canonical form refuses every float. It prints what each of our functions says about
a copy of the example mandate with that one change (only the public half of C0042's key is used).
"""

import json
import sys

from common.canonical import mandate_signing_bytes
from common.contracts import CONTRACTS_DIR, mandate_problems
from common.ed25519 import mandate_signature_valid, public_jwk, synthetic_key

sys.stdout.reconfigure(encoding="utf-8")
path = CONTRACTS_DIR / "examples" / "mandate.example.json"
mandate = dict(json.loads(path.read_text(encoding="utf-8")), max_amount_per_txn=5000.0)
print(f"max_amount_per_txn = {mandate['max_amount_per_txn']!r}")
print(f"mandate_problems:        {mandate_problems(mandate)}")
try:
    mandate_signing_bytes(mandate)
except ValueError as error:
    print(f"mandate_signing_bytes:   ValueError: {error}")
customer = public_jwk(synthetic_key("principal C0042"))
print(f"mandate_signature_valid: {mandate_signature_valid(mandate, customer)}")
