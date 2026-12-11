"""python kya.py baseline: what the rule-based baseline decides for session logs (PLAN 1.11).

    python kya.py baseline contracts/golden/G04_injected_agent_outside_mandate/log.json
    python kya.py baseline data/raw

A folder means every .jsonl file in it (the bank writes one per visit). That works in every
shell; PowerShell and cmd don't expand data/raw/*.jsonl themselves.

For each log it prints the action, the event it was decided at, and every rule that fired,
with the event that proves it. The policy itself is evaluation/baselines/rule_based.py; this
file only reads files and prints, so the frozen policy stays one small file.

A file that can't be read, or isn't a valid session log, is reported in words and skipped,
with exit code 1 at the end. The baseline only decides logs the bank could really write.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from common.contracts import read_log, session_problems
from common.reason_codes import format_inr
from evaluation.baselines.rule_based import (
    BASELINE_VERSION,
    NEW_PAYEE_STEP_UP_ABOVE_INR,
    decide_rule_baseline,
)

THRESHOLD = f"₹{format_inr(NEW_PAYEE_STEP_UP_ABOVE_INR)}"

# Each rule in words, for people reading the output.
RULE_WORDS = {
    "mandate_amount": "payment above the mandate's per-payment limit (or the limit is unreadable)",
    "mandate_payee": "payee not among the mandate's bound payees (or the list is unreadable)",
    "mandate_category": "merchant category not allowed by the mandate (or the list is unreadable)",
    "automation_flag": "the browser reports it is automated (navigator.webdriver)",
    "new_payee_amount": f"first payment to this payee, above {THRESHOLD}",
}


def log_files(paths: list[Path]) -> list[Path]:
    """The files named, with each folder replaced by the .jsonl files inside it."""
    files: list[Path] = []
    for path in paths:
        files += sorted(path.glob("*.jsonl")) if path.is_dir() else [path]
    return files


def describe(path: Path) -> tuple[bool, list[str]]:
    """The printed lines for one log file, and whether it could be decided."""
    try:
        log = read_log(path)
    except (OSError, UnicodeDecodeError, ValueError) as error:  # JSON errors are ValueErrors
        return False, [f"{path}: can't read it ({error})"]
    except RecursionError:  # JSON nested deeper than Python can follow
        return False, [f"{path}: can't read it (nested too deep)"]
    problems = session_problems(log)
    if problems:
        return False, [f"{path}: not a valid session log ({problems[0]})"]

    decision = decide_rule_baseline(log)
    lines = [f"{path}: {decision.action} (decided at {decision.decided_at})"]
    lines += [
        f"    {hit.action:<8} {hit.event_id:<10} {RULE_WORDS[hit.rule]}" for hit in decision.hits
    ]
    if not decision.hits:
        lines.append("    no rule fired")
    return True, lines


def main(argv: list[str] | None = None) -> int:
    # Windows consoles can't print ₹ by default (CONTEXT §7).
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(
        prog="python kya.py baseline",
        description="Decide session logs with the frozen rule-based baseline (design p.27).",
    )
    parser.add_argument(
        "logs", nargs="+", type=Path, help="session logs (.json or .jsonl), or folders of .jsonl"
    )
    args = parser.parse_args(argv)

    print(
        f"Rule baseline {BASELINE_VERSION}: block on a mandate breach; step up on an "
        f"automation flag or a new payee above {THRESHOLD}"
    )
    files = log_files(args.logs)
    if not files:
        print("No session logs found (a folder is searched for .jsonl files only).")
        return 1
    all_decided = True
    for path in files:
        decided, lines = describe(path)
        all_decided &= decided
        print("\n".join(lines))
    return 0 if all_decided else 1


if __name__ == "__main__":
    sys.exit(main())
