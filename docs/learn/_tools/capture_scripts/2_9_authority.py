"""Book 2, chapter 2.9: the authority lane on four payments (the books' own script).

Golden G02 (a genuine agent inside its mandate) and G04 (an injected agent outside its own) as
recorded; then G02 with the same payment sent twice in the visit (a retry, one minute apart),
and G02 carrying a forged copy of its mandate (the per-payment limit raised, the signature
copied). Each is scored by the engine with the store its store_facts declare
(engine/tests/golden_store.py), in replay mode with no lane over its time budget
(`score_with_timings(..., replay_overruns=[])`), so a busy machine can't change the output.
Prints the authority lane's findings with their floors, then the rule floor and the action.
Reads the goldens and the registry; writes nothing.
"""

import copy
import json
import sys
from pathlib import Path

from engine.score import score_with_timings
from engine.tests.golden_store import golden_view

sys.stdout.reconfigure(encoding="utf-8")


def golden(prefix):
    folder = next(Path("contracts/golden").glob(prefix + "*"))
    log = json.loads((folder / "log.json").read_text(encoding="utf-8"))
    facts = json.loads((folder / "expected.json").read_text(encoding="utf-8"))["store_facts"]
    return log, facts


def show(title, log, facts):
    decision, _, _ = score_with_timings(log, golden_view(facts, log), replay_overruns=[])
    d = decision["details"]
    print(title)
    for i in d["evidence"]:
        if i["lane"] == "authority":
            print(f"  {i['code']:<30} floor {str(i['min_action']):<8} {i['text']}")
    print(f"  rule floor {d['hard_floor']}, action {decision['action']}")


g02, g02_facts = golden("G02")
g04, g04_facts = golden("G04")
show("G02, as recorded (₹1,840 bill)", g02, g02_facts)
show("G04, as recorded (₹9,500 transfer)", g04, g04_facts)

retry = copy.deepcopy(g02)
tx = [e for e in retry if e["event_type"] == "transaction"][-1]
first = {**copy.deepcopy(tx), "event_id": "e100", "timestamp_ms": tx["timestamp_ms"] - 60_000}
retry.insert(retry.index(tx), first)
show("G02 with the payment sent twice in one visit", retry, g02_facts)

forged = copy.deepcopy(g02)
tx = [e for e in forged if e["event_type"] == "transaction"][-1]
tx["agent_mandate"]["max_amount_per_txn"] = 50_000  # same id, same signature
show("G02 carrying a forged copy of its mandate", forged, g02_facts)
