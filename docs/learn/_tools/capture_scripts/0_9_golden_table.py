"""The 11 golden sessions at a glance, read from contracts/golden/ at the pinned commit.

The books' own script (read-only): for each golden it prints the true class, whether it is
fraud, the expected action range, the number of events in its log and the payment it makes.
Then the totals chapter 0.9 quotes, and the label schema's typologies the goldens cover.
"""

import json
import sys
from pathlib import Path

from common.reason_codes import format_inr

sys.stdout.reconfigure(encoding="utf-8")
GOLDEN = Path("contracts/golden")


def read(folder: Path, name: str):
    return json.loads((folder / name).read_text(encoding="utf-8"))


rows, events, paying, fraud, typologies = [], 0, 0, 0, set()
for folder in sorted(GOLDEN.glob("G*")):
    log, label, expected = (read(folder, n) for n in ("log.json", "label.json", "expected.json"))
    payment = next((e["transaction"] for e in log if e["event_type"] == "transaction"), None)
    what = f"₹{format_inr(payment['amount'])} to {payment['payee_id']}" if payment else "no payment"
    span = f"{expected['min_action']}..{expected['max_action']}"
    fraud_word = "yes" if label["is_fraud"] else "no"
    rows.append(
        f"{folder.name[:3]}  {label['actor_class']:<12} {fraud_word:<5} {span:<14} "
        f"{len(log):>3}  {what}"
    )
    events += len(log)
    paying += payment is not None
    fraud += label["is_fraud"]
    typologies.add(label["typology"])

print("id   class        fraud expected      events  payment")
print("\n".join(rows))
print(f"{len(rows)} goldens: {len(rows) - fraud} legitimate, {fraud} fraud; {events} events;")
print(f"{paying} make a payment, {len(rows) - paying} make none")
schema = json.loads(Path("contracts/label.schema.json").read_text(encoding="utf-8"))
enum = schema["properties"]["typology"]["enum"]
print(f"typologies covered: {len(typologies & set(enum))} of the label schema's {len(enum)}")
