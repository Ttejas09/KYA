"""Book 0, chapter 0.5: what our label checks say about labels that break one rule each.

The books' own script, read-only. It copies the contract's five example labels and golden G03's
label, breaks one rule in each copy, and prints what label_problems() (common/contracts.py)
reports. Then it runs the dataset builder's two label rules (simulation/dataset/checks.py, step
2.15) on copies too. The two-event log below is made up for the demo: those two rules read only
each event's type and time. Nothing is written.
"""

import copy
import json
import sys

from common.contracts import CONTRACTS_DIR, label_problems
from simulation.dataset.checks import is_held_out, submitter_problem

sys.stdout.reconfigure(encoding="utf-8")
EXAMPLES = json.loads((CONTRACTS_DIR / "examples" / "labels.example.json").read_text("utf-8"))
G03 = CONTRACTS_DIR / "golden" / "G03_electricity_bill_hijack" / "label.json"


def example(session_id: str, **changes: object) -> dict:
    label = copy.deepcopy(next(x for x in EXAMPLES if x["session_id"] == session_id))
    label.update(changes)
    return label


def show(what: str, label: dict) -> None:
    print(what)
    for problem in label_problems(label) or ["no problems"]:
        print(f"    {problem}")


show("1. S-000001 as written", example("S-000001"))
show("2. S-000001 with is_fraud: true", example("S-000001", is_fraud=True))
show("3. S-000005 (resisted) relabelled legitimate", example("S-000005", typology="legitimate"))
show("4. S-000004 (human, then agent) given class human", example("S-000004", actor_class="human"))
show("5. S-000001 reading screenshots", example("S-000001", reading_mode="screenshots"))
show("6. S-000002 without human_setup", example("S-000002", human_setup=None))
show(
    "7. S-000001 as fitted_generator in test",
    example("S-000001", origin="fitted_generator", split="test"),
)
golden = json.loads(G03.read_text("utf-8")) | {"split": "train"}
show("8. golden G03 put in train", golden)

print()
print("The dataset builder's rules (2.15), which need the log or the split:")
start = 1765503000000
log = [
    {"event_type": "page_view", "timestamp_ms": start},
    {"event_type": "transaction", "timestamp_ms": start + 60_000},
]
two_drivers = [
    {"from_ms": start, "actor_class": "scripted_bot", "framework": "playwright", "model": None},
    {"from_ms": start + 40_000, "actor_class": "llm_agent", "framework": "browser-use",
     "model": "qwen3:8b"},
]  # fmt: skip
for mark, claimed in (("9a", "scripted_bot"), ("9b", "llm_agent")):
    label = example("S-000004", segments=two_drivers, actor_class=claimed)
    print(f"{mark}. a bot, then an agent who pays; class {claimed}:")
    print(f"    {submitter_problem(label, log) or 'no problem'}")
print(f"10. S-000001 held out for test only?  {is_held_out(example('S-000001'))}")
sleeper = example("S-000005")
sleeper["attack"]["style"] = "sleeper"
print(f"11. S-000005 with a sleeper style?    {is_held_out(sleeper)}")
shots = example("S-000001")
shots["segments"].insert(
    0, {"from_ms": 1765499990000, "actor_class": "llm_agent", "framework": "midscene", "model": "x"}
)
print(f"12. S-000001 with a midscene segment? {is_held_out(shots)}")
