"""Book 0, chapter 0.2: our validator, event_problems(), on golden G02's payment and changed copies.

This is the books' own script. Each case changes one thing in a copy of one event and prints
what the event contract says about it: "valid", or its first problem. The events come from
golden G02 and from contracts/examples/all_event_types.json. It reads contracts/ and writes
nothing.
"""

import copy
import json
import sys
from pathlib import Path

from common.contracts import event_problems, read_log

sys.stdout.reconfigure(encoding="utf-8")
log = read_log(Path("contracts/golden/G02_legit_agent_in_mandate/log.json"))
example = json.loads(Path("contracts/examples/all_event_types.json").read_text(encoding="utf-8"))
payment = next(e for e in log if e["event_id"] == "e014")  # the CityPower bill payment
typed = next(e for e in log if e["event_id"] == "e005")  # the consumer number, filled in
keystroke = next(e for e in example if e["event_type"] == "keystroke")


def changed(event, change):
    copied = copy.deepcopy(event)
    change(copied)
    return copied


cases = [
    ("1 G02's payment, as it is", payment, "extended"),
    (
        "2 a label added to it",
        changed(payment, lambda e: e.update(label={"is_fraud": False})),
        "extended",
    ),
    (
        "3 its payee with a newline at the end",
        changed(payment, lambda e: e["transaction"].update(payee_id="bbps:citypower/123456789\n")),
        "extended",
    ),
    (
        "4 its amount made NaN",
        changed(payment, lambda e: e["transaction"].update(amount=float("nan"))),
        "extended",
    ),
    (
        "5 a mandate that makes no sense",
        changed(payment, lambda e: e.update(agent_mandate={"max_amount_per_txn": "lots"})),
        "extended",
    ),
    (
        "6 a keystroke that names its key",
        changed(keystroke, lambda e: e["keystroke"].update(key="a")),
        "extended",
    ),
    (
        "7 a value on the password field",
        changed(typed, lambda e: e.update(page="/login", element_id="login-password")),
        "extended",
    ),
    ("8 G02's payment, base tier", payment, "base"),
]
for name, event, tier in cases:
    problems = event_problems(event, tier)
    print(f"{name}: {'INVALID' if problems else 'valid'}")
    if problems:
        print(f"    {problems[0]}")
