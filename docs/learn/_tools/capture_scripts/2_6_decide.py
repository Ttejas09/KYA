"""Book 2, chapter 2.6: the strictest of four, on three goldens, decided by our engine at the pin.

This is the books' own script. Each golden is scored as the engine tests score it: a real
StateStore holding the golden's own store_facts and the agent registry, viewed as of the
golden's decision moment (engine/tests/golden_store.py). Lane times depend on how busy the
machine is, so each golden is scored twice: once live, printing only which lanes ran over their
10 ms budget, and once with every lane judged on time (`replay_overruns=[]`, the replay switch
of engine/score.py), whose decision is printed: the four candidate actions, the one chosen,
the first reasons. Then G04 is replayed from its audit record. Nothing is written.
"""

import json
import sys
from pathlib import Path

from engine.runtime import audit_record
from engine.score import replay_problems, score_with_timings
from engine.tests.golden_store import golden_view

sys.stdout.reconfigure(encoding="utf-8")
GOLDEN = Path("contracts/golden")


def golden(prefix: str) -> tuple[list[dict], dict]:
    folder = next(GOLDEN.glob(f"{prefix}*"))
    expected = json.loads((folder / "expected.json").read_text("utf-8"))
    return json.loads((folder / "log.json").read_text("utf-8")), expected.get("store_facts", {})


for prefix in ("G01", "G04", "G08"):
    log, facts = golden(prefix)
    _, _, live_overruns = score_with_timings(log, golden_view(facts, log))
    decision, _, _ = score_with_timings(log, golden_view(facts, log), replay_overruns=[])
    d = decision["details"]
    amount = f"{d['exposure_basis']} ₹{d['exposure_inr']:,.0f}"
    print(f"--- {prefix}: {amount}, class {decision['agent_class']}")
    print(f"p_fraud {d['p_fraud']}, trust score {decision['agent_trust_score']}")
    print("expected cost (₹):", d["expected_cost_inr"])
    for name, action in d["action_candidates"].items():
        print(f"  {name:<15} {action}")
    print(f"action: {decision['action']}   degraded: {d['degraded']}")
    print("reasons:", d["reason_code_ids"][:3])
    print("decision line:", d["decision_line"])
    print(f"live run on this machine, lanes over their budget: {live_overruns}")

log, facts = golden("G04")
decision, lane_ms, _ = score_with_timings(log, golden_view(facts, log), replay_overruns=[])
record = audit_record(decision, lane_ms, [])
print("--- G04 audit record (keys):", sorted(record))
print("replay_problems:", replay_problems(record, log, golden_view(facts, log)))
