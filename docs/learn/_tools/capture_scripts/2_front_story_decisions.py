"""The running story's three goldens (G01, G02, G03) through the engine at the pinned commit.

The books' own script, read-only (Book 2, "The running story so far"). It scores each golden log
exactly as engine/tests/test_goldens.py does: engine.score() on a state view built from the
golden's own store_facts (engine/tests/golden_store.py). For each it prints who model A says
was driving, the four candidates the action is the strictest of, the expected cost of each
action, and the action. scoring_latency_ms changes from run to run, so it is left out.

The service scores in a warm process (design p.21: nothing loads per request), and a lane that
runs past its 10 ms budget is marked degraded and fails safe (engine/runtime.py). On a busy,
shared laptop that can happen to any lane, so the script scores the three goldens once to warm
up, then scores each golden up to 10 times, one second apart, and prints the first decision in
which no lane ran over its budget (only fusion, which isn't built, is degraded). It says which
pass that was; if no pass was clean, it prints the last one and names the lanes that ran over.
Nothing is written anywhere.
"""

import json
import sys
import time
from pathlib import Path

from engine import score
from engine.tests.golden_store import golden_view

sys.stdout.reconfigure(encoding="utf-8")
GOLDEN = Path("contracts/golden")
STORY = ["G01_human_bill_payment", "G02_legit_agent_in_mandate", "G03_electricity_bill_hijack"]


def decide(name: str) -> tuple[dict, dict]:
    folder = GOLDEN / name
    log = json.loads((folder / "log.json").read_text("utf-8"))
    expected = json.loads((folder / "expected.json").read_text("utf-8"))
    return expected, score(log, golden_view(expected.get("store_facts", {}), log))


for name in STORY:  # the warm-up pass, not printed
    decide(name)

for name in STORY:
    passes = 0
    while True:
        passes += 1
        expected, decision = decide(name)
        details = decision["details"]
        over = [lane for lane in details["degraded"] if lane != "fusion"]
        if not over or passes == 10:
            break
        time.sleep(1.0)
    costs = details["expected_cost_inr"]
    budget = f"no lane over budget (pass {passes})" if not over else f"over budget: {over}"
    print(f"{name[:3]}  amount {details['exposure_inr']:,.0f} rupees   [{budget}]")
    print(f"  expected range     {expected['min_action']} to {expected['max_action']}")
    print(f"  agent_class        {decision['agent_class']}")
    print(
        f"  p_fraud            {details['p_fraud']}   (degraded: {', '.join(details['degraded'])})"
    )
    print("  expected cost      " + "  ".join(f"{a} {c:,.2f}" for a, c in costs.items()))
    for candidate, action in details["action_candidates"].items():
        print(f"  {candidate:18} {action}")
    print(
        f"  action             {decision['action']}   (trust score {decision['agent_trust_score']})"
    )
    print()
