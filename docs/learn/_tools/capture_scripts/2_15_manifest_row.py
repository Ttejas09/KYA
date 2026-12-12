"""Chapter 2.15: one train session in data/splits/, as the frozen split records it (read-only).

The books' own script. It prints the manifest row of S-10ab41e88215 (a train-split agent run)
and of its fitted-generator copies, then the same session's entries in SPLITS.json: its split,
the SHA-256 of its log and label, and the framework fold that holds it out. Train rows only.
"""

import json
from pathlib import Path

SESSION = "S-10ab41e88215"
splits = Path("data/splits")
rows = [json.loads(line) for line in (splits / "manifest.jsonl").read_text("utf-8").splitlines()]
for row in rows:
    if SESSION in (row["session_id"], row["parent_session_id"]):
        print(json.dumps(row))
summary = json.loads((splits / "SPLITS.json").read_text("utf-8"))
print(f"membership: {summary['membership'][SESSION]}")
print(f"files: {json.dumps(summary['files'][SESSION], indent=1)}")
print(f"held out by the fold: {[f for f, ids in summary['folds'].items() if SESSION in ids]}")
