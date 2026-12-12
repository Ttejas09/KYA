"""The 11 golden sessions through the scorer as it is at the pinned commit (read-only).

The books' own script. It does what engine/tests/test_goldens.py does: each golden's
store_facts become a real state store (engine/tests/golden_store.py), viewed as of the
golden's decision moment, and the engine scores the log. It prints the expected range next
to what the engine decides today, the exposure A it used, and any must_cite code it did not
cite. Fusion (PLAN 2.12) is not built, so p_fraud is 0.5 and fusion is listed as degraded.
"""

import json
import sys
from pathlib import Path

from common.reason_codes import format_inr
from engine import score
from engine.tests.golden_store import golden_view

sys.stdout.reconfigure(encoding="utf-8")

degraded = set()
print(
    "id   expected        today  score  p    floor    A (basis)                must_cite not cited"
)
for folder in sorted(Path("contracts/golden").glob("G*")):
    expected = json.loads((folder / "expected.json").read_text(encoding="utf-8"))
    log = json.loads((folder / "log.json").read_text(encoding="utf-8"))
    decision = score(log, golden_view(expected.get("store_facts", {}), log))
    details = decision["details"]
    degraded |= set(details["degraded"])
    cited = {item["code"] for item in details["evidence"]}
    missing = [code for code in expected["must_cite"] if code not in cited]
    span = f"{expected['min_action']}..{expected['max_action']}"
    exposure = f"₹{format_inr(details['exposure_inr'])} ({details['exposure_basis']})"
    print(
        f"{folder.name[:3]}  {span:<15} {decision['action']:<6} {decision['agent_trust_score']:>5}"
        f"  {details['p_fraud']:<4} {str(details['hard_floor']):<8} {exposure:<24} "
        f"{', '.join(missing) or '-'}"
    )
print("degraded on every line:", ", ".join(sorted(degraded)))
