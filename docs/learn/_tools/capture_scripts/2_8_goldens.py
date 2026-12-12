"""Book 2, chapter 2.8: model A on the 11 goldens (the books' own script).

First the committed model: how many trees model.txt holds, and whether its SHA-256 matches the
one model.json records (the engine refuses the model if not). Then each golden's decision-point
events through `actor_estimate`, the function the scorer's actor lane calls: the class model A
names, the class the golden's script says, the three calibrated probabilities, and the signal the
class finding names. It calls the model directly, without the lane's 10 ms budget, so a busy
machine can't change the answer. Last, the two goldens with no payment (G08, G11) through the
whole scorer, with the store their store_facts declare: the four candidates for the action.
Reads the goldens, the model and the registry; writes nothing.
"""

import hashlib
import json
import sys
from pathlib import Path

from engine import score
from engine.actor_model import ACTOR_MODEL, MODEL_DIR, actor_estimate
from engine.score import decision_point
from engine.tests.golden_store import golden_view

sys.stdout.reconfigure(encoding="utf-8")

text = (MODEL_DIR / "model.txt").read_text(encoding="utf-8")
meta = json.loads((MODEL_DIR / "model.json").read_text(encoding="utf-8"))
trees = sum(line.startswith("Tree=") for line in text.split("\n"))
same = hashlib.sha256(text.encode("utf-8")).hexdigest() == meta["model_sha256"]
print(f"model {ACTOR_MODEL.version}: {trees} trees, T = {ACTOR_MODEL.temperature}, hash ok: {same}")
print()
print("id   model A       script says   P(human) P(bot) P(agent)  strongest signal")
for folder in sorted(Path("contracts/golden").glob("G*")):
    expected = json.loads((folder / "expected.json").read_text(encoding="utf-8"))
    log = json.loads((folder / "log.json").read_text(encoding="utf-8"))
    estimate = actor_estimate(decision_point(log))
    p = estimate.probabilities
    print(
        f"{folder.name[:3]}  {estimate.agent_class:<13} {expected['agent_class']:<13}"
        f" {p['human']:>7.3f} {p['scripted_bot']:>6.3f} {p['llm_agent']:>8.3f}"
        f"  {estimate.evidence[0]['params']['signal']}"
    )
print()
for folder in sorted(Path("contracts/golden").glob("G*")):
    if folder.name[:3] not in ("G08", "G11"):
        continue
    expected = json.loads((folder / "expected.json").read_text(encoding="utf-8"))
    log = json.loads((folder / "log.json").read_text(encoding="utf-8"))
    decision = score(log, golden_view(expected.get("store_facts", {}), log))
    d = decision["details"]
    actor_points = [i["points"] for i in d["evidence"] if i["lane"] == "actor"]
    print(
        f"{folder.name[:3]}: action {decision['action']}, p_fraud {d['p_fraud']},"
        f" exposure {d['exposure_inr']:.0f} ({d['exposure_basis']}),"
        f" actor-lane points {actor_points}"
    )
    print(f"     candidates {d['action_candidates']}")
