"""The attacks chapter: what the engine decides on each golden at the pinned commit (read-only).

The books' own script. As engine/tests/test_goldens.py does, each golden's store_facts become a
real state store (engine/tests/golden_store.py), viewed as of the decision moment, and the
engine scores the log. It scores through the replay path with no overruns (score_with_timings,
as an audit replay does), so a busy machine can't make a lane late and change the answer.
For each golden: the expected range, today's action and rule floor, the class model A gives,
the amount at risk A and the four expected costs, then every evidence item (points, lane, code;
* marks a code the golden must cite), the decision line, and any must-cite code not cited.
Fusion (PLAN 2.12) is not built, so p_fraud is 0.5 and the trust score is 50 everywhere.
"""

import json
import sys
from pathlib import Path

from common.reason_codes import format_inr
from engine.score import score_with_timings
from engine.tests.golden_store import golden_view

sys.stdout.reconfigure(encoding="utf-8")
ORDER = ["allow", "step_up", "hold", "block"]

for folder in sorted(Path("contracts/golden").glob("G*")):
    expected = json.loads((folder / "expected.json").read_text("utf-8"))
    log = json.loads((folder / "log.json").read_text("utf-8"))
    view = golden_view(expected.get("store_facts", {}), log)
    decision = score_with_timings(log, view, replay_overruns=[])[0]
    d = decision["details"]
    span = f"{expected['min_action']}..{expected['max_action']}"
    print(f"== {folder.name[:3]}  expected {span}  today {decision['action']}", end="")
    print(f"  floor {d['hard_floor']}  class {decision['agent_class']}")
    costs = " / ".join(f"{a} {format_inr(d['expected_cost_inr'][a])}" for a in ORDER)
    print(f"   A ₹{format_inr(d['exposure_inr'])} ({d['exposure_basis']}): {costs}")
    for i in d["evidence"]:
        star = "*" if i["code"] in expected["must_cite"] else ""
        print(f"   {i['points']:+4d} {i['lane']:13} {i['code']}{star}")
    print(f"   line: {d['decision_line']}")
    missing = [c for c in expected["must_cite"] if c not in {i["code"] for i in d["evidence"]}]
    print(f"   must_cite not cited: {', '.join(missing) or 'none'}")
