"""Chapter 2.11: the authenticity lane on real goldens, scored by the engine at the pinned commit.

The books' own script, read-only. Like engine/tests/test_authenticity.py, it takes golden G02
(agent A0007 paying a bill inside the mandate its customer signed), changes one of its two
signature checks or its mandate, and scores each version against the golden's own store
(engine/tests/golden_store.py). Goldens G01 (a person), G06 (an agent in the customer's own
browser) and G07 (a stolen mandate) are scored as they are. Model A names the class; nothing is
mocked. For each case: the check that speaks for the payment, the identity and mandate codes the
decision cites, the rule floor and the final action. Fusion is not built, so p_fraud is 0.5.
It scores through the engine's replay path with no overruns (score_with_timings, as an audit
replay does), so a busy machine can't make a lane late and change the class between runs.
"""

import copy
import json
import sys
from pathlib import Path

from engine.lanes import check_of, payment_check
from engine.score import score_with_timings
from engine.tests.golden_store import REGISTRY_FILE, golden_view

sys.stdout.reconfigure(encoding="utf-8")
GOLDEN = Path("contracts/golden")
SHOWN = {"MANDATE_ABSENT", "MANDATE_SIGNATURE_INVALID", "MANDATE_WITHIN_SCOPE"}
REGISTRY = {c["agent_id"]: c for c in json.loads(REGISTRY_FILE.read_text("utf-8"))}


def golden(prefix):
    folder = next(GOLDEN.glob(f"{prefix}_*"))
    log = json.loads((folder / "log.json").read_text("utf-8"))
    return log, json.loads((folder / "expected.json").read_text("utf-8"))["store_facts"]


def parts(log):
    checks = [e for e in log if e["event_type"] == "agent_identity"]
    return checks, [e for e in log if e["event_type"] == "transaction"][-1]


def first_forged(log):
    first = parts(log)[0][0]
    first["agent_identity"].update(signature="failed", failure_reason="bad_signature")
    first.pop("agent_id")


def payment_unsigned(log):
    checks, tx = parts(log)
    checks[-1]["agent_identity"].update(signature="absent", key_thumbprint=None)
    checks[-1].pop("agent_id")
    tx.pop("agent_id")


def first_by_a0011(log):
    first = parts(log)[0][0]
    first["agent_identity"]["key_thumbprint"] = REGISTRY["A0011"]["keys"][0]["kid"]
    first["agent_id"] = "A0011"


def no_mandate(log):
    parts(log)[1].pop("agent_mandate")


CASES = [
    ("G02 as recorded", "G02", None),
    ("G02, first request forged", "G02", first_forged),
    ("G02, payment request unsigned", "G02", payment_unsigned),
    ("G02, first request by A0011", "G02", first_by_a0011),
    ("G02, mandate removed", "G02", no_mandate),
    ("G01 a person, as recorded", "G01", None),
    ("G06 as recorded", "G06", None),
    ("G07 as recorded", "G07", None),
]
for name, prefix, change in CASES:
    log, facts = golden(prefix)
    log = copy.deepcopy(log)
    if change:
        change(log)
    decision = score_with_timings(log, golden_view(facts, log), replay_overruns=[])[0]
    d = decision["details"]
    speaks = payment_check([check_of(e) for e in parts(log)[0]])
    said = "none" if speaks is None else f"{speaks.event_id} {speaks.signature}"
    codes = [i["code"] for i in d["evidence"] if i["lane"] == "authenticity" or i["code"] in SHOWN]
    print(f"{name} (class {decision['agent_class']}, ₹{d['exposure_inr']:,.0f})")
    print(f"   speaks: {said:15} floor: {d['hard_floor']!s:8} action: {decision['action']}")
    print(f"   codes:  {', '.join(codes)}")
