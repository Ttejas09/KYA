"""Book 0, chapter 0.2: to_base() on golden G02, event by event.

This is the books' own script. It strips G02's log with our own to_base() and prints, for each
event, whether it stays and which fields it loses; then both checks: the original against the
extended schema, the stripped log against the strict base schema. Reads contracts/ only.
"""

import sys
from pathlib import Path

from common.contracts import SCHEMA_FILES, load_schema, read_log, session_problems, to_base

sys.stdout.reconfigure(encoding="utf-8")
log = read_log(Path("contracts/golden/G02_legit_agent_in_mandate/log.json"))
base = to_base(log)
kept = {e["event_id"] for e in base}
base_fields = set(load_schema(SCHEMA_FILES["base"])["properties"])

for event in log:
    name = f"{event['event_id']} {event['event_type']:<15}"
    if event["event_id"] in kept:
        lost = sorted(set(event) - base_fields)
        print(f"{name} kept, loses: {', '.join(lost) or 'nothing'}")
    else:
        print(f"{name} dropped: not one of the brief's six types")
print(f"{len(log)} events before, {len(base)} after")
print("original, extended schema:", session_problems(log) or "valid")
print("stripped, base schema:    ", session_problems(base, "base") or "valid")
