"""Book 2, chapter 2.9: one mandate id, three documents, three counter keys (the books' own script).

Golden G02's genuine mandate M-0101; a forgery that copies it, id and signature included, with
the per-payment limit raised; and a new version the customer really signed with the same id.
For each: does its signature verify with customer C0101's device key, and which `mandate_key`
(common/state_items.py) its counters and compiled rules live under. Then the two counter fields
G02's payment fills. Reads golden G02 only; writes nothing.
"""

import json
import sys
from pathlib import Path

from common import state_items as si
from common.ed25519 import mandate_signature_valid, public_jwk, sign_mandate, synthetic_key

sys.stdout.reconfigure(encoding="utf-8")
folder = next(Path("contracts/golden").glob("G02*"))
log = json.loads((folder / "log.json").read_text(encoding="utf-8"))
tx = [e for e in log if e["event_type"] == "transaction"][-1]
customer = synthetic_key("principal C0101")  # the published synthetic key of the goldens
genuine = tx["agent_mandate"]
forged = {**genuine, "max_amount_per_txn": 50_000}  # same id, same signature, wider limit
resigned = sign_mandate({k: v for k, v in forged.items() if k != "signature"}, customer)
for name, m in (("genuine", genuine), ("forged copy", forged), ("re-signed", resigned)):
    ok = mandate_signature_valid(m, public_jwk(customer))
    print(
        f"{name:<12} {m['mandate_id']}  limit {m['max_amount_per_txn']:>6}"
        f"  signature verifies: {ok!s:<5}  key {si.mandate_key(m)[:20]}…"
    )
print()
paid, amount = tx["timestamp_ms"], tx["transaction"]["amount"]
print("G02's payment fills, on the genuine key:")
print(f"  {si.MANDATE_DAY}/{si.india_day(paid)}  +1 payment")
print(f"  {si.MANDATE_TOTAL}/{si.period_id(genuine['period'], paid)}  +{si.paise(amount)} paise")
print(f"  {si.MANDATE_COUNTED}/{tx['session_id']}  + {tx['event_id']}")
