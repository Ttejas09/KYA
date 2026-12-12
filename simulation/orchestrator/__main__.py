"""The orchestrator's command line (PLAN 2.1).

    python kya.py plan --batch-seed B1 [--scale 0.1] [--only bots] [--machines machines.json]
        writes data/plans/plan_<machine>.json, one per laptop, and prints what is in them
    python kya.py run --plan data/plans/plan_lead.json [--out DIR] [--only bots|agents]
        [--agent-model claude-haiku-5-5] [--agent-share 0.5] [--screenshot-model <ollama tag>]
        runs one laptop's plan; resumable; packs DIR/outbox_<machine>.zip
    python kya.py merge <outbox zips>
        combines the laptops' outboxes into data/

A machines file names each laptop and what it can run, with * as a wildcard:

    {"lead": ["bot:*", "agent:*", "model:*", "sealed"], "jatin": ["bot:*"]}

Only the lead's laptop has the sealed cards. Printed summaries are counts only, never card text.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVERYTHING = {"local": {"bot:*", "agent:*", "model:*", "sealed"}}


def cmd_plan(args: argparse.Namespace) -> int:
    from simulation.orchestrator.cards import (
        CARDS_DIR,
        SEALED_ZIP,
        CardInfo,
        card_index,
        cards_digest,
    )
    from simulation.orchestrator.plan import Plan, split_by_machine, write_plan
    from simulation.orchestrator.schedule import build_plan
    from simulation.orchestrator.world_view import load_world

    world = load_world()
    cards: list[CardInfo] = [] if args.only == "bots" else card_index(CARDS_DIR, SEALED_ZIP)
    runs, mandates, edits = build_plan(world, cards, args.batch_seed, args.scale, args.hard_mode)
    if args.only != "all":
        runs = [r for r in runs if (r.bot is not None) == (args.only == "bots")]
    machines = EVERYTHING
    if args.machines:
        machines = {k: set(v) for k, v in json.loads(args.machines.read_text("utf-8")).items()}
    sealed = {c.card_id for c in cards if c.sealed}
    for machine, share in split_by_machine(runs, machines, sealed).items():
        used = {r.agent.mandate_key for r in share if r.agent and r.agent.mandate_key}
        # Each laptop's plan names only the cards it runs (none: no digest at all).
        card_ids = {r.card["card_id"] for r in share if r.card}
        digest = cards_digest(card_ids, CARDS_DIR, SEALED_ZIP) if card_ids else ""
        plan = Plan(
            batch_seed=args.batch_seed,
            machine=machine,
            world_digest=world.digest,
            cards_digest=digest,
            runs=share,
            mandates={k: v for k, v in mandates.items() if k in used},
            edits=edits,
        )
        path = args.out / f"plan_{machine}.json"
        write_plan(plan, path)
        families = Counter(r.scenario_id.split(".")[0] for r in share)
        windows = Counter(r.window for r in share)
        print(f"{path}: {len(share)} runs {dict(families)} {dict(windows)}")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    from simulation.orchestrator.cards import CARDS_DIR, SEALED_ZIP
    from simulation.orchestrator.runner import Runner

    plan_name = args.plan.stem.removeprefix("plan_")
    out = args.out or ROOT / "data" / "runs" / plan_name
    runner = Runner(
        args.plan,
        out,
        cards_dir=CARDS_DIR,
        zip_path=SEALED_ZIP,
        agent_model=args.agent_model,
        agent_share=args.agent_share,
        screenshot_model=args.screenshot_model,
    )
    counts = runner.run(only=args.only)
    print(f"{out}: {counts}")
    print(f"outbox: {out / f'outbox_{plan_name}.zip'}")
    return 0 if not counts.get("error") else 1


def cmd_merge(args: argparse.Namespace) -> int:
    from simulation.orchestrator.merge import MergeError, merge

    try:
        written = merge(args.outboxes)
    except MergeError as problem:
        print(f"refusing: {problem}")
        return 1
    print(f"merged into data/: {written}")
    return 0


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    parser = argparse.ArgumentParser(prog="python -m simulation.orchestrator")
    commands = parser.add_subparsers(dest="command", required=True)
    plan = commands.add_parser("plan", help="write one run plan per laptop")
    plan.add_argument("--batch-seed", required=True)
    plan.add_argument("--scale", type=float, default=1.0)
    # PLAN 4.1: mimicry levels 0-2 (level 3 in test only); off, so B1 replans byte for byte.
    plan.add_argument("--hard-mode", action="store_true")
    plan.add_argument("--only", choices=("all", "bots", "agents"), default="all")
    plan.add_argument("--machines", type=Path, default=None)
    plan.add_argument("--out", type=Path, default=ROOT / "data" / "plans")
    plan.set_defaults(func=cmd_plan)
    run = commands.add_parser("run", help="run one laptop's plan (resumable)")
    run.add_argument("--plan", type=Path, required=True)
    run.add_argument("--out", type=Path, default=None)
    run.add_argument("--only", choices=("all", "bots", "agents"), default="all")
    # decisions/agents-on-claude-haiku.md: the page-code and accessibility runs' model, and the
    # share of agent runs kept (0.5 of a --scale 0.5 plan = agents at 0.25).
    run.add_argument("--agent-model", default=None)
    run.add_argument("--agent-share", type=float, default=1.0)
    # The screenshot runs' vision model: qwen3-vl:8b doesn't fit an 8 GB GPU, and the plain
    # qwen3-vl tags always think, so use an Instruct tag such as qwen3-vl:4b-instruct
    # (2026-12-11; decisions/orchestrator.md §8).
    run.add_argument("--screenshot-model", default=None)
    run.set_defaults(func=cmd_run)
    merge = commands.add_parser("merge", help="combine outboxes into data/")
    merge.add_argument("outboxes", type=Path, nargs="+")
    merge.set_defaults(func=cmd_merge)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
