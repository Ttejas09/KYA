"""Book 1, chapter 1.7: where a synthetic customer's device keys come from. The books' own script.

Prints, for customer C0101 (the running story's customer, golden G02), the public label each
phone's key is derived from and that key's id (its RFC 7638 thumbprint), then checks device 1
against the principal_key_id in golden G02's mandate. Last, it shows why a customer id may not
hold a space. Only public halves and key ids are printed; no private key's bytes. Writes nothing.
"""

import json
import sys
from pathlib import Path

from simulation.principals.device_keys import _key_label, device_key_id, device_key_record

sys.stdout.reconfigure(encoding="utf-8")
for device in (1, 2):
    label = _key_label("C0101", device)
    print(f"device {device}: label {label!r:30} key id {device_key_id('C0101', device)}")

g02 = json.loads(Path("contracts/golden/G02_legit_agent_in_mandate/log.json").read_text("utf-8"))
mandate = next(e["agent_mandate"] for e in g02 if e["event_type"] == "transaction")
print("G02's mandate names", mandate["principal_key_id"])
print("same as device 1:", mandate["principal_key_id"] == device_key_id("C0101", 1))

record = device_key_record("C0101", 1, added_at=1_761_000_000_000)
print("what the bank stores:", sorted(record), "with key fields", sorted(record["key"]))

try:
    device_key_id("C0101 device 2")
except ValueError as error:
    print("customer 'C0101 device 2':", error)
