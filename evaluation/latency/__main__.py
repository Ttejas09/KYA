"""`python kya.py latency`: time the scorer on this machine and write results/latency/.

How it works: every golden log, plus every recorded log in data/raw/ (if any), is scored as the
service scores it (evaluation/latency/__init__.py), `--repeat` times each, in one warm process.
The table printed here and the JSON written beside it carry the CPU's name, so a number is never
quoted without its machine. Only timings are read from the logs; no label is ever opened.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from evaluation.latency import GOLDEN, ROOT, run


def default_logs() -> list[Path]:
    goldens = sorted(GOLDEN.glob("G*/log.json"))
    recorded = sorted((ROOT / "data" / "raw").glob("*.jsonl"))
    return goldens + recorded


def print_report(result: dict) -> None:
    m, total = result["machine"], result["total_ms"]
    print(f"Machine: {m['cpu']} | Python {m['python']} | {m['os']}")
    print(
        f"{result['visits']} visits x {result['repeat']} = {result['decisions_timed']} decisions"
        f" (store seeded in {result['seed_load_s']} s, not timed)"
    )
    verdict = "meets" if result["meets_target"] else "MISSES"
    print(
        f"Total, body in -> answer ready: p50 {total['p50']} ms, p95 {total['p95']} ms,"
        f" p99 {total['p99']} ms, max {total['max']} ms ({verdict} p95 <= 30 ms, max < 100 ms)"
    )
    print("\nStep (design p.21)                                    target       p50      p95")
    for row in result["steps"]:
        if row.get("measured") == "not built":
            print(f"  {row['step']:<52} {row['target']:<10} not built")
            continue
        mark = "" if row["within"] else "  over"
        print(
            f"  {row['step']:<52} {row['target']:<10} {row['p50_ms']:>7.3f} {row['p95_ms']:>8.3f}"
            f"{mark}"
        )
    lanes = result["allegiance_and_context_lanes"]
    setup = result["input_setup"]
    print(f"  (allegiance and context lanes, no p.21 row: p50 {lanes['p50']}, p95 {lanes['p95']})")
    print(f"  (bounding the input and finding the payment: p50 {setup['p50']}, p95 {setup['p95']})")
    digest = result["input_hash"]
    print(f"  (the audit's hash of the log: p50 {digest['p50']}, p95 {digest['p95']})")
    print("\nBy log length (events in the visit)      decisions     p50      p95      max")
    for row in result["by_length"]:
        print(
            f"  {row['events']:<38} {row['decisions']:>9} {row['p50']:>7.3f}"
            f" {row['p95']:>8.3f} {row['max']:>8.3f}"
        )
    print("\nPadded with telemetry (the input bound)  events sent     p50      p95      max")
    for row in result["padded"]:
        print(
            f"  {row['visit']:<38} {row['events_sent']:>11} {row['p50']:>7.3f}"
            f" {row['p95']:>8.3f} {row['max']:>8.3f}"
        )
    reasons: dict[str, int] = {}
    for row in result["skipped"]:
        reasons[row["why"]] = reasons.get(row["why"], 0) + 1
    for why, count in reasons.items():
        print(f"Skipped {count} visit(s) the scorer refuses today: {why}")


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="kya.py latency", description=__doc__)
    parser.add_argument("logs", nargs="*", type=Path, help="log files (default: goldens + raw)")
    parser.add_argument("--repeat", type=int, default=50, help="times each visit is scored")
    parser.add_argument("--out", type=Path, default=ROOT / "results" / "latency")
    args = parser.parse_args(argv)
    if args.repeat < 1:
        parser.error("--repeat must be at least 1")
    result = run(args.logs or default_logs(), repeat=args.repeat)
    print_report(result)
    args.out.mkdir(parents=True, exist_ok=True)
    out = args.out / "latency.json"
    with out.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"\nWrote {out}")
    return 0 if result["meets_target"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
