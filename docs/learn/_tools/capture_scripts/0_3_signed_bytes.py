"""Book 0, chapter 0.3: the exact bytes the customer's key signs for the example mandate.

The books' own script, read-only. It calls our functions (common/canonical.py, common/ed25519.py)
on contracts/examples/mandate.example.json and prints what they produce. The customer key is the
public half of C0042's synthetic device key; no private key is ever printed.
"""

import hashlib
import json
import sys

from common.canonical import MANDATE_LABEL, mandate_signing_bytes
from common.contracts import CONTRACTS_DIR
from common.ed25519 import mandate_signature_valid, public_jwk, synthetic_key
from common.jwk import b64url_decode

sys.stdout.reconfigure(encoding="utf-8")
examples = CONTRACTS_DIR / "examples"
mandate = json.loads((examples / "mandate.example.json").read_text(encoding="utf-8"))
lock = json.loads((examples / "canonical_vectors.json").read_text(encoding="utf-8"))

signed = mandate_signing_bytes(mandate)
print(f"label: {MANDATE_LABEL!r}, {len(MANDATE_LABEL)} bytes")
print(f"signed bytes: {len(signed)} bytes in all; 'signature' among them: {b'signature' in signed}")
print("--- the bytes, as text ---")
print(signed.decode("utf-8"))
print("---")
digest = hashlib.sha256(signed).hexdigest()
print(f"SHA-256 of the bytes:   {digest}")
print(f"lock in the contract:   {lock['mandate_example']['signing_bytes_sha256']}")
signature = mandate["signature"]
print(f"signature: {len(signature)} characters = {len(b64url_decode(signature))} bytes")
customer = public_jwk(synthetic_key("principal C0042"))  # only the public half is used
print(f"customer C0042's device key id: {customer['kid']}")
print(f"the mandate names that key:     {mandate['principal_key_id'] == customer['kid']}")
print(f"signature verifies:             {mandate_signature_valid(mandate, customer)}")
respelled = dict(reversed(list(mandate.items())))  # the same fields, written in reverse order
print(f"same fields, reverse order:     {mandate_signature_valid(respelled, customer)}")
raised = dict(mandate, max_amount_per_txn=50000, max_total_per_period=50000)
print(f"limits raised to 50,000:        {mandate_signature_valid(raised, customer)}")
