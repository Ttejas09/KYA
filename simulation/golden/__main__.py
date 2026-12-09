"""Write the golden sessions to contracts/golden/ (run with `python kya.py golden`).

Each golden gets a folder with three files:
  log.json       the session log, as the bank would record it
  label.json     the answer key (contracts/label.schema.json)
  expected.json  what the scorer must do, traced to the design's pages
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from simulation.golden.scenarios import Golden, build_all

GOLDEN_DIR = Path(__file__).resolve().parents[2] / "contracts" / "golden"


def render_files(golden: Golden) -> dict[str, str]:
    """The exact text of each file, so a test can compare it with what's committed."""

    def as_text(value: Any) -> str:
        return json.dumps(value, indent=2, ensure_ascii=False) + "\n"

    return {
        "log.json": as_text(golden.events),
        "label.json": as_text(golden.label),
        "expected.json": as_text(golden.expected),
    }


ACTION_WORDS = {"allow": "allow", "step_up": "step-up", "hold": "hold", "block": "block"}


def render_index(goldens: list[Golden]) -> str:
    """contracts/golden/README.md, built from the goldens so it can never go out of date."""
    lines = [
        "# Golden sessions",
        "",
        "Hand-designed sessions with a known right answer (PLAN 0.9). Each folder has",
        "`log.json` (the session), `label.json` (the answer key) and `expected.json` (what the",
        "scorer must do, traced to design pages). They are built by `python kya.py golden` from",
        "the scripts in `simulation/golden/scenarios.py`. **Don't edit these files by hand**: a",
        "test checks they match their scripts.",
        "",
        "Expected actions follow the design's typology table (p.22-24). Fraud must get *at",
        "least* the listed action (stricter is never wrong for fraud). Legitimate sessions must",
        "be allowed.",
        "",
        "| Golden | What happens | Class | Fraud? | Expected | Must cite |",
        "|---|---|---|---|---|---|",
    ]
    for golden in goldens:
        expected, label = golden.expected, golden.label
        low, high = ACTION_WORDS[expected["min_action"]], ACTION_WORDS[expected["max_action"]]
        action = low if low == high else f"at least {low}"
        cites = ", ".join(f"`{code}`" for code in expected["must_cite"][:3])
        fraud = "yes" if label["is_fraud"] else "no"
        lines.append(
            f"| [{expected['golden_id']}]({golden.folder}/expected.json) | {expected['title']} "
            f"| {label['actor_class']} | {fraud} | {action} | {cites} |"
        )
    lines += [
        "",
        "Every signature in these logs is genuine: customers sign mandates with synthetic device",
        "keys, and agents sign with synthetic keys (`common/ed25519.py`).",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    goldens = build_all()
    for golden in goldens:
        folder = GOLDEN_DIR / golden.folder
        folder.mkdir(parents=True, exist_ok=True)
        for name, text in render_files(golden).items():
            (folder / name).write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {golden.folder:<38} {len(golden.events):>3} events")
    (GOLDEN_DIR / "README.md").write_text(render_index(goldens), encoding="utf-8", newline="\n")
    print("wrote README.md (the index)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
