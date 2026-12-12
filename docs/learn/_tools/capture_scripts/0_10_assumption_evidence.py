"""Does every assumption point at real evidence? Read-only, at the pinned commit.

The books' own script. It reads docs/decisions/assumptions.md, counts the design's assumptions
(A1-A11) and ours (the B rows), lists each A's status line, checks every test name the
page cites in backticks (is there a `def test_...(` with that name in the repository?), and
counts the decision files in docs/decisions/.
"""

import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
page = Path("docs/decisions/assumptions.md").read_text(encoding="utf-8")

a_ids = re.findall(r"^### (A\d+)\.", page, flags=re.M)
b_ids = re.findall(r"^\| (B\d+) \|", page, flags=re.M)
print(f"design assumptions: {len(a_ids)} ({a_ids[0]}-{a_ids[-1]})")
print(f"assumptions we added: {len(b_ids)} ({b_ids[0]}-{b_ids[-1]})")

for a_id, body in re.findall(r"^### (A\d+)\..*?\n(.*?)(?=^### |^---)", page, flags=re.M | re.S):
    status = re.search(r"^- \*\*Status:\*\* (.*)$", body, flags=re.M)
    words = status.group(1).replace("**", "").split(". ")[0] if status else "(no status line)"
    print(f"  {a_id:<4} {words}")

cited = sorted(set(re.findall(r"`(test_\w+)`", page)))
defined = set()
for path in Path(".").rglob("*.py"):
    if ".venv" not in path.parts:
        defined |= set(re.findall(r"^\s*def (test_\w+)\(", path.read_text("utf-8"), flags=re.M))
missing = [name for name in cited if name not in defined]
print(f"tests cited by name: {len(cited)}; found as a def: {len(cited) - len(missing)}")
print("missing:", ", ".join(missing) or "none")
records = [path.name for path in Path("docs/decisions").glob("*.md") if path.name != "README.md"]
print(f"decision files beside the README: {len(records)}")
