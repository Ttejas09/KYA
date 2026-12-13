"""`python kya.py dataset build [--freeze] | check | generate` (PLAN 2.15, 3.20).

build     clean, split and check the merged batch in data/ and the copies in data/generated/,
          then write each label's split and data/splits/ (manifest.jsonl, SPLITS.json).
          --freeze marks the split final.
check     confirm no session's log or label changed since the build.
--v2      (build, check) dataset v2: v1's train + validation and batch B2 -> data/splits_v2/
          (simulation/dataset/v2.py, decisions/batch-b2.md); v1 is read, never written.
generate  copy the kept train sessions into data/generated/ (the fitted generator, PLAN 3.20);
          run `build` afterwards to take them in.
shortcuts look for a single fact that gives the answer away, in train and validation only
          -> data/splits/SHORTCUTS.json
pack      the dataset and labels as one archive for the submission -> dist/kya-dataset-v1.zip
          (+ .sha256); unzip it at the repo root. The lead runs it (it reads data/runs/).
          --v2: dataset v2 (v1, batch B2 and data/splits_v2/) -> dist/kya-dataset-v2.zip

Both print counts, ids and short reasons only, never text from a log, a page or a card.
"""

from __future__ import annotations

import argparse
import sys

from simulation.dataset.build import build_dataset, check_dataset, write_shortcut_report
from simulation.dataset.pack import ROOT, pack_dataset
from simulation.dataset.sources import DatasetError
from simulation.generator.copies import generate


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
    build.add_argument("--v2", action="store_true", help="dataset v2 (v1 + batch B2)")
    check = commands.add_parser("check", help="confirm nothing changed since the build")
    check.add_argument("--v2", action="store_true", help="dataset v2")
    commands.add_parser("generate", help="copy train sessions into data/generated/")
    commands.add_parser("shortcuts", help="look for shortcuts in train and validation")
    pack = commands.add_parser("pack", help="the dataset and labels as one zip for the submission")
    pack.add_argument("--v2", action="store_true", help="dataset v2: v1 + batch B2 + splits_v2")
    pack.add_argument("--out", help="default: dist/kya-dataset-v1.zip (v2: -v2.zip)")
    args = parser.parse_args(argv)

    if args.command == "pack":
        from pathlib import Path

        try:
            name = "kya-dataset-v2.zip" if args.v2 else "kya-dataset-v1.zip"
            summary = pack_dataset(ROOT / "data", Path(args.out or ROOT / "dist" / name), args.v2)
        except FileNotFoundError as error:
            print(f"nothing packed: {error}")
            return 1
        print(f"packed     {summary['files']} files -> {summary['out']}")
        print("by folder  ", ", ".join(f"{k} {n}" for k, n in summary["by_folder"].items()))
        print("sha256     ", summary["sha256"])
        return 0

    if args.command == "shortcuts":
        report = write_shortcut_report()
        for check in report["checks"]:
            print(f"{check['comparison']}: {check['positive']} vs {check['negative']}")
            print("  flagged   ", ", ".join(check["flagged"]) or "none")
            if check["markers"] and not check["flagged"]:
                print("  markers   ", ", ".join(check["markers"]), "(reported, not flagged)")
            strongest = ", ".join(f"{k} {v}" for k, v in list(check["strongest"].items())[:5])
            print("  strongest ", strongest)
        mule = report["mule_account_age"]
        print(f"mule account age: AUC {mule['auc_younger_is_mule']}, flagged {mule['flagged']}")
        print("device hashes:", report["device_hashes"])
        return 1 if any(c["flagged"] for c in report["checks"][:2]) or mule["flagged"] else 0

    if args.command == "generate":
        try:
            summary = generate()
        except (DatasetError, ValueError) as error:
            print(f"nothing generated: {error}")
            return 1
        print(f"copies     {summary['copies']} of {summary['parents']} train sessions")
        print("by class   ", ", ".join(f"{k} {n}" for k, n in summary["by_class"].items()))
        print("no room    ", summary["copies_without_room"], "copies")
        not_copied = summary["units_not_copied"]
        print("not copied ", ", ".join(f"{k}: {n}" for k, n in not_copied.items()) or "none")
        return 0

    if args.command == "build" and args.v2:
        from simulation.dataset.v2 import build_v2

        try:
            summary = build_v2(freeze=args.freeze)
        except DatasetError as error:
            print(f"dataset v2 not built: {error}")
            return 1
        for split, table in summary["counts"].items():
            total = sum(table.values())
            print(f"{split:<11} {total:>4}  " + ", ".join(f"{k} {n}" for k, n in table.items()))
        for split, table in summary["agent_fraud"].items():
            print(f"agent fraud {split:<11} " + ", ".join(f"{k} {n}" for k, n in table.items()))
        print("B2 dropped ", summary["excluded_b2"] or "none")
        print("frozen     ", "yes" if summary["frozen"] else "no (build --v2 --freeze when final)")
        return 0
    if args.command == "build":
        try:
            print_summary(build_dataset(freeze=args.freeze))
        except DatasetError as error:
            print(f"dataset not built: {error}")
            return 1
        return 0
    if args.v2:
        from simulation.dataset.v2 import check_v2

        problems = check_v2()
    else:
        problems = check_dataset()
    for problem in problems[:20]:
        print(problem)
    print(f"{len(problems)} problems" if problems else "the dataset matches its split")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
