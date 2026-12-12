"""The running story's three goldens (G01, G02, G03) through the scorer at the pinned commit.

The books' own script, read-only. It scores each golden log exactly as
engine/tests/test_goldens.py does: engine.score() on a state view built from the golden's own
store_facts (engine/tests/golden_store.py). It prints the decision's main fields and leaves out
scoring_latency_ms, which changes from run to run. Nothing is written anywhere.
"""

import json
import sys
from pathlib import Path

from engine import score
from engine.tests.golden_store import golden_view

sys.stdout.reconfigure(encoding="utf-8")
GOLDEN = Path("contracts/golden")
STORY = ["G01_human_bill_payment", "G02_legit_agent_in_mandate", "G03_electricity_bill_hijack"]

for name in STORY:
    folder = GOLDEN / name
    log = json.loads((folder / "log.json").read_text("utf-8"))
    expected = json.loads((folder / "expected.json").read_text("utf-8"))
    decision = score(log, golden_view(expected.get("store_facts", {}), log))
    details = decision["details"]
    candidates = details["action_candidates"]
    print(f"{name[:3]}  expected {expected['min_action']} to {expected['max_action']}")
    print(f"  agent_class        {decision['agent_class']}")
    print(f"  p_fraud            {details['p_fraud']}")
    print(f"  agent_trust_score  {decision['agent_trust_score']}")
    print(f"  exposure_inr       {details['exposure_inr']}")
    print(f"  cost_optimal       {candidates['cost_optimal']}")
    print(f"  rule_floor         {candidates['rule_floor']}")
    print(f"  degraded           {', '.join(details['degraded'])}")
    print(f"  action             {decision['action']}")
    print(f"  reasons            {', '.join(details['reason_code_ids'])}")
    print()
