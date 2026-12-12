"""Goldens G03-G11 through the real scorer at the pin. The books' own script, read-only.

For each attack golden: the typology (label.json), the lanes of the codes it must cite
(expected.json and the catalogue), the range of actions it expects, and what engine.score
decides on the golden's own store facts, the same way engine/tests/test_goldens.py does.
"""

import json
import sys
from pathlib import Path

from engine import score
from engine.evidence import CATALOGUE
from engine.tests.golden_store import golden_view

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
LANES = ("actor", "authenticity", "authority", "allegiance", "context")

for folder in sorted(Path("contracts/golden").glob("G*")):
    if folder.name[:3] in ("G01", "G02"):
        continue  # the two legitimate goldens
    expected = json.loads((folder / "expected.json").read_text("utf-8"))
    label = json.loads((folder / "label.json").read_text("utf-8"))
    log = json.loads((folder / "log.json").read_text("utf-8"))
    decision = score(log, golden_view(expected.get("store_facts", {}), log))
    must = expected["must_cite"]
    lanes = {CATALOGUE["codes"][code]["lane"] for code in must}
    cited = {item["code"] for item in decision["details"]["evidence"]}
    missing = [code for code in must if code not in cited]
    want = f"{expected['min_action']}..{expected['max_action']}"
    floor = decision["details"]["hard_floor"] or "-"
    print(f"{folder.name[:3]} {label['typology']}")
    print(f"    lanes: {', '.join(lane for lane in LANES if lane in lanes)}")
    print(f"    expects {want}, scorer: {decision['action']} (rule floor {floor})")
    print(f"    must-cite codes not cited: {', '.join(missing) or 'none'}")
