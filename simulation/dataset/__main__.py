"""`python kya.py dataset build [--freeze] | check` (PLAN 2.15).

build   clean, split and check the merged batch in data/, then write each label's split and
        data/splits/ (manifest.jsonl, SPLITS.json). --freeze marks the split final.
check   confirm no kept session's log or label changed since the build.

Both print counts, ids and short reasons only, never text from a log, a page or a card.
"""

from __future__ import annotations

import argparse
import sys

from simulation.dataset.build import build_dataset, check_dataset
from simulation.dataset.sources import DatasetError


def print_summary(summary: dict) -> None:
    for split, table in summary["counts"].items():
        total = sum(table.values())
        print(f"{split:<11} {total:>4}  " + ", ".join(f"{k} {n}" for k, n in table.items()))
    print("dropped    ", ", ".join(f"{k} {n}" for k, n in summary["excluded"].items()) or "none")
    print("folds      ", ", ".join(f"{k} {len(v)}" for k, v in summary["folds"].items()))
    print("frozen     ", "yes" if summary["frozen"] else "no (build --freeze when final)")


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="kya.py dataset")
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build", help="clean, split, check and write the dataset")
    build.add_argument("--freeze", action="store_true", help="mark the split final")
    commands.add_parser("check", help="confirm nothing changed since the build")
    args = parser.parse_args(argv)

    if args.command == "build":
        try:
            print_summary(build_dataset(freeze=args.freeze))
        except DatasetError as error:
            print(f"dataset not built: {error}")
            return 1
        return 0
    problems = check_dataset()
    for problem in problems[:20]:
        print(problem)
    print(f"{len(problems)} problems" if problems else "the dataset matches its split")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
