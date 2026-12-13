"""`python kya.py eval`: every reported table and figure, rebuilt (PLAN 4.5–4.9).

    eval [--split validation] [--bootstrap 1000] [--no-campaign]
        development: evaluates validation (the test split stays closed)
    eval freeze
        PLAN 4.5: records the commit, model and data hashes in evaluation/FREEZE.json and tags
        the repo; only then does `eval --split test` open the test split, once
    eval --split test
    eval v2-test
        dataset v2's single test read: fusion-1.0.0 vs fusion-2.0.0 on v2's test split, once,
        after `dataset build --v2 --freeze` -> results/fusion_v2/test.json (batch-b2.md §6)
    eval v2-report
        fusion retrained on hijacked agents (not deployed) beside the live model
        -> results/v2_retrained/; reads no test split

Writes results/evaluation/<split>/ (metrics.json, REPORT.md, decision_map.png) and
results/evaluation/ (hijack_replay.png, latency_histogram.png, campaign_immunity.json).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from evaluation import metrics, show_pieces
from evaluation.replay_eval import FREEZE_FILE, evaluate_split

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "evaluation"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def freeze() -> int:
    """PLAN 4.5: refuse a dirty tree; record what the single test run will use; tag it."""
    if git("status", "--porcelain", "--", "engine", "common", "jobs", "models", "contracts"):
        print("refused: engine/, common/, jobs/, models/ or contracts/ has uncommitted changes")
        return 1
    if FREEZE_FILE.exists():
        print(f"already frozen: {FREEZE_FILE.relative_to(ROOT)}")
        return 1
    commit = git("rev-parse", "HEAD")
    record = {
        "commit": commit,
        "models": {
            str(p.relative_to(ROOT)).replace("\\", "/"): sha256(p)
            for p in sorted((ROOT / "models").rglob("*"))
            if p.is_file() and p.suffix in (".json", ".txt", ".lgb", ".pkl")
        },
        "splits": sha256(ROOT / "data" / "splits" / "SPLITS.json"),
        "manifest": sha256(ROOT / "data" / "splits" / "manifest.jsonl"),
        "catalogue": sha256(ROOT / "contracts" / "reason_codes.toml"),
    }
    FREEZE_FILE.write_text(json.dumps(record, indent=1) + "\n", "utf-8", newline="\n")
    tag = f"results-freeze-{commit[:8]}"
    git("tag", tag, commit)
    print(f"frozen at {commit[:8]}, tagged {tag}; commit {FREEZE_FILE.name}, then run --split test")
    return 0


def fmt(v: Any) -> str:
    if isinstance(v, dict) and "value" in v:
        ci = v.get("ci95")
        value = v["value"]
        text = f"{value:,.4g}" if isinstance(value, float) else str(value)
        return text + (f" [{ci[0]:,.4g}, {ci[1]:,.4g}]" if ci else "")
    if isinstance(v, float):
        return f"{v:,.4g}"
    return "not computed" if v is None else str(v)


def report(split: str, study: dict[str, Any]) -> str:
    lines = [f"# KYA evaluation: {split} split", ""]
    if split != "test":
        lines += [
            "Development numbers on validation. The headline results are the test run (4.5).",
            "",
        ]
    lines += [
        "## Required metrics (95% bootstrap intervals over sessions)",
        "",
        "| Metric | Value |",
        "|---|---|",
    ]
    lines += [f"| {k} | {fmt(v)} |" for k, v in study["headline"].items()]
    latency_file = ROOT / "results" / "latency" / "latency.json"
    if latency_file.exists():  # PLAN 2.14 / 4.10: the scorer timed step by step
        lat = json.loads(latency_file.read_text("utf-8"))
        total, cpu = lat["total_ms"], lat["machine"]["cpu"]
        lines += [f"| latency p50 / p95 / p99 (ms, {cpu}) | "
                  f"{total['p50']} / {total['p95']} / {total['p99']} (budget 100) |"]  # fmt: skip
    lines += [
        "",
        "Hard mode (a stretch goal in the brief, p.6) was not run: every recorded session is",
        "mimicry level 0, so the mimicry dial below has one level. The mimicry code exists",
        "(actors/bots/mimicry.py, actors/agents/mimicry.py, `kya.py plan --hard-mode`).",
    ]
    for name in ("mimicry_dial", "ablation_ladder", "schema_stress", "cost_sensitivity", "fairness",
                 "leave_one_framework_out", "grid_alignment"):  # fmt: skip
        body = json.dumps(study[name], indent=1, ensure_ascii=False, default=str)
        lines += ["", f"## {name.replace('_', ' ').capitalize()}", "", "```", body, "```"]
    return "\n".join(lines) + "\n"


def evaluate(split: str, bootstrap: int, campaign: bool) -> int:
    metrics.BOOTSTRAP = bootstrap
    folder = OUT / split
    folder.mkdir(parents=True, exist_ok=True)
    rows = evaluate_split(split)
    units = metrics.units_of(rows)
    study = metrics.every_study(units, ROOT / "results")
    study["grid_alignment"] = metrics.grid_alignment(rows)
    study["frozen_at"] = (
        json.loads(FREEZE_FILE.read_text("utf-8")) if FREEZE_FILE.exists() else None
    )
    (folder / "metrics.json").write_text(
        json.dumps(study, indent=1, ensure_ascii=False, default=str) + "\n", "utf-8", newline="\n"
    )
    (folder / "REPORT.md").write_text(report(split, study), "utf-8", newline="\n")
    points = [
        (
            r.decision["details"]["exposure_inr"],
            r.decision["details"]["p_fraud"],
            r.decision["action"],
        )
        for r in rows
    ]
    show_pieces.decision_map(points, folder / "decision_map.png", f"Decision map: {split} split")
    show_pieces.hijack_replay(OUT / "hijack_replay.png")
    show_pieces.latency_histogram(ROOT / "results" / "latency" / "latency.json",
                                  OUT / "latency_histogram.png")  # fmt: skip
    if campaign:  # kept apart from every headline number (design p.19, p.28)
        with_hot = metrics.units_of(evaluate_split(split, hot_list=True))
        plain = metrics.headline(units)
        hot = metrics.headline(with_hot)
        keys = [
            k for k in plain if k.startswith(("roc_auc/full", "pr_auc/full", "cost_per_1000/KYA"))
        ]
        result = {"split": split, "without hot list": {k: plain[k] for k in keys},
                  "with hot list": {k: hot[k] for k in keys},
                  "sessions hitting the hot list": sum(u.hot_hit for u in with_hot),
                  "fraud sessions hitting it": sum(u.hot_hit and u.fraud for u in with_hot),
                  "cost_per_1000/KYA + hot-list block/dataset":
                      metrics.cost_per_1000(with_hot, metrics.with_hot_list_block)}  # fmt: skip
        (OUT / f"campaign_immunity_{split}.json").write_text(
            json.dumps(result, indent=1) + "\n", "utf-8", newline="\n"
        )
    head = study["headline"]
    print(f"{split}: {head['sessions']['value']} sessions, {head['fraud']['value']} fraud")
    for k in ("macro_f1", "roc_auc/full", "pr_auc/full", "cost_per_1000/KYA/dataset",
              "cost_per_1000/rule baseline (v1.0.0)/dataset", "cost_per_1000/allow-all/dataset",
              "reason_coverage"):  # fmt: skip
        print(f"  {k}: {fmt(head[k])}")
    print(f"  -> {folder.relative_to(ROOT)}")
    return 0


# Training order: novelty reads models A and B; fusion reads every lane's models.
RETRAIN = ("actor-a", "actor-b", "goals", "novelty", "fusion")


def reproduce(bootstrap: int) -> int:
    """PLAN 5.3, "rebuild every reported number with one command": check the frozen dataset,
    retrain every model from it, compare each model file with the hash FREEZE.json recorded,
    then rerun the evaluation (the test split too, as the freeze allows). A model that doesn't
    come out byte-identical is reported, never hidden; `git checkout models/` restores ours."""
    py = sys.executable
    steps = [[py, "-m", "simulation.dataset", "check"]]
    steps += [[py, "-m", "training", name] for name in RETRAIN]
    for command in steps:
        print(">", " ".join(command[2:]), flush=True)
        if subprocess.call(command, cwd=ROOT) != 0:
            print("stopped: that step failed")
            return 1
    frozen = json.loads(FREEZE_FILE.read_text("utf-8")) if FREEZE_FILE.exists() else {}
    same = True
    for name, digest in frozen.get("models", {}).items():
        ok = sha256(ROOT / name) == digest
        same &= ok
        print(f"  {name}: {'byte-identical to the frozen model' if ok else 'DIFFERS'}")
    for split in ("validation", "test") if frozen else ("validation",):
        evaluate(split, bootstrap, campaign=True)
    print("every model reproduced exactly" if same else "some models differ (see above)")
    return 0 if same else 1


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="kya.py eval")
    parser.add_argument(
        "action", nargs="?", choices=["freeze", "reproduce", "v2-test", "v2-report"]
    )
    parser.add_argument("--split", default="validation", choices=["validation", "test"])
    parser.add_argument("--bootstrap", type=int, default=metrics.BOOTSTRAP)
    parser.add_argument("--no-campaign", action="store_true")
    args = parser.parse_args(argv)
    if args.action == "freeze":
        return freeze()
    if args.action == "reproduce":
        return reproduce(args.bootstrap)
    if args.action == "v2-report":  # the retrained model's results -> results/v2_retrained/
        from evaluation.v2_report import write_report

        write_report()
        print("results/v2_retrained/REPORT.md written")
        return 0
    if args.action == "v2-test":  # dataset v2's single test read (decisions/batch-b2.md §6)
        from evaluation.v2_test import evaluate_v2_test

        metrics.BOOTSTRAP = args.bootstrap
        print(json.dumps(evaluate_v2_test(), indent=1, default=float))
        return 0
    return evaluate(args.split, args.bootstrap, not args.no_campaign)


if __name__ == "__main__":
    raise SystemExit(main())
