"""The orchestrator's command line (PLAN 2.1).

    python kya.py plan --batch-seed B1 [--scale 0.1] [--only bots] [--machines machines.json]
        writes data/plans/plan_<machine>.json, one per laptop, and prints what is in them
    python kya.py plan --batch-seed B2 --after B1 [--attack-repeats 2] [--probes]
        [--pilot 20 --part pilot|rest] [--operator 2|3|mix]
        B2, the card batch (decisions/batch-b2.md): cards only, on B2's timeline, each card in
        B1's window. --part pilot writes the pilot's cards only; --part rest every other card.
        Both parts come from one build, so build them with the same flags (only --operator and
        --part may differ): then their customers, times and run ids never clash.
    python kya.py plan --batch-seed B2 --after B1 --part new --cards-file F
        --first-run-number 6001 --avoid-customers-from data/b2 [--probes]
        a later part of B2: only the card ids in F, numbered from the given run, never on a
        customer already recorded in data/b2 (so no bank shows another part's runs)
    python kya.py plan --batch-seed B2 --after B1 --part test --first-run-number 7001
        --avoid-customers-from data/b2 [--probes]
        v2's test (blind cards only): the cards B1 put in its test window, once each, in B2's
        test window; never on a customer already recorded in data/b2
    python kya.py run --plan data/plans/plan_lead.json [--out DIR] [--only bots|agents]
        [--agent-model claude-haiku-5-5] [--agent-share 0.5] [--screenshot-model <ollama tag>]
        runs one laptop's plan; resumable; packs DIR/outbox_<machine>.zip
    python kya.py merge [--data-dir data/b2] <outbox zips>
        combines the laptops' outboxes into data/ (B2: into its own root, data/b2)
    python -m simulation.orchestrator diagnose --data-dir data/b2
        what each card run ended in, per operator line (counts only; diagnose.py)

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
    from simulation.orchestrator.schedule import (
        blind_test_cards,
        build_plan,
        chosen_cards,
        pilot_card_ids,
    )
    from simulation.orchestrator.world_view import load_world

    options = batch_options(args)
    avoid: set[str] = set()
    prior_bills: list[list[str]] = []
    if args.after:
        # Only the earlier batch's (customer, biller) pairs are read here, never card text.
        prior = json.loads(args.prior_world.read_text(encoding="utf-8"))
        if prior.get("batch", {}).get("batch_seed") != args.after:
            raise SystemExit(f"{args.prior_world} is not {args.after}'s run world")
        prior_bills = prior["plan"]["card_bills"]
    if args.avoid_customers_from:
        avoid, more_bills = recorded_customers(args.avoid_customers_from)
        prior_bills = prior_bills + more_bills
    world = load_world()
    cards: list[CardInfo] = [] if args.only == "bots" else card_index(CARDS_DIR, SEALED_ZIP)
    if args.part == "test":  # metadata only: each card's id, sealed flag and readers
        listed = ROOT / "data" / "b2" / "r2_cards.txt"  # round 2's ids: never test
        non_blind = set(listed.read_text(encoding="utf-8").split()) if listed.is_file() else set()
        cards = blind_test_cards(cards, options, non_blind)
    if args.cards_file:
        wanted = set(args.cards_file.read_text(encoding="utf-8").split())
        missing = wanted - {c.card_id for c in cards}
        if missing:
            raise SystemExit(f"cards not found: {sorted(missing)}")
        cards = [c for c in cards if c.card_id in wanted]
    report: dict = {}
    runs, mandates, edits = build_plan(
        world,
        cards,
        args.batch_seed,
        args.scale,
        args.hard_mode,
        options,
        prior_bills,
        report,
        avoid,
    )
    if report.get("unhosted_pairs"):  # card ids and counts only
        skipped = report["unhosted_pairs"]
        print(f"attack/twin pairs with no host, skipped: {sum(skipped.values())} {skipped}")
    if args.part in ("pilot", "rest"):
        pilot = pilot_card_ids(chosen_cards(cards, args.scale), options, args.batch_seed)
        runs = [r for r in runs if (r.card is not None and r.card["card_id"] in pilot)
                == (args.part == "pilot")]  # fmt: skip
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
            timeline=options.timeline,
            probes=args.probes,
        )
        # A later batch's files carry its seed and part, so they never overwrite B1's plans or
        # each other (plan_B2-pilot_local.json -> run folder data/runs/B2-pilot_local).
        name = f"{args.batch_seed}-{args.part}_{machine}" if args.after else machine
        path = args.out / f"plan_{name}.json"
        write_plan(plan, path)
        families = Counter(r.scenario_id.split(".")[0] for r in share)
        windows = Counter(r.window for r in share)
        print(f"{path}: {len(share)} runs {dict(families)} {dict(windows)}")
    return 0


def recorded_customers(data_dir: Path) -> tuple[set[str], list[list[str]]]:
    """Customers a merged root already recorded (their runs and accounts they opened), and the
    (customer, biller) bills its plans renumbered: a later part keeps away from both."""
    customers: set[str] = set()
    runs = data_dir / "runs.jsonl"
    for line in runs.read_text(encoding="utf-8").split("\n") if runs.is_file() else []:
        if line:
            record = json.loads(line)
            customers.update(c for c in [record["principal_id"]] if c)
            customers.update(record.get("changed_customers", []))
    world = data_dir / "state" / "run_world.json"
    bills = (
        json.loads(world.read_text(encoding="utf-8"))["plan"]["card_bills"]
        if world.is_file()
        else []
    )
    return customers, bills


def batch_options(args: argparse.Namespace):
    """B1's defaults, or (--after B1) B2's card batch with the lead's repeats and operator."""
    from dataclasses import replace

    from simulation.orchestrator.schedule import AFTER, BatchOptions

    if not args.after:
        later = (args.cards_file, args.first_run_number, args.avoid_customers_from)
        if (
            args.part != "all"
            or args.pilot
            or args.operator
            or args.attack_repeats != 1
            or any(later)
        ):
            raise SystemExit("the B2 options (--part, --pilot, --cards-file ...) need --after")
        return BatchOptions()
    if args.part == "new":
        if args.pilot or not (args.cards_file and args.first_run_number):
            raise SystemExit("--part new needs --cards-file and --first-run-number, no --pilot")
    elif args.part == "test":
        if args.pilot or args.cards_file or not args.first_run_number:
            raise SystemExit("--part test needs --first-run-number, no --pilot or --cards-file")
    elif args.part != "all" and not args.pilot:
        raise SystemExit("--part needs --pilot")
    return replace(
        AFTER[args.after],
        attack_repeats=args.attack_repeats,
        operator=args.operator,
        pilot_cards=args.pilot,
        first_run_number=args.first_run_number or AFTER[args.after].first_run_number,
        # The new part's cards are round 2's, written with the repo open: never test.
        train_val_only=args.part == "new",
    )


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
        prior_world=args.prior_world,
        carry_from=args.carry_from,
    )
    counts = runner.run(only=args.only)
    print(f"{out}: {counts}")
    print(f"outbox: {out / f'outbox_{runner.plan.machine}.zip'}")  # named after the machine
    return 0 if not counts.get("error") else 1


def cmd_merge(args: argparse.Namespace) -> int:
    from simulation.orchestrator.merge import MergeError, merge

    try:
        written = merge(args.outboxes, args.data_dir)
    except MergeError as problem:
        print(f"refusing: {problem}")
        return 1
    print(f"merged into {args.data_dir}: {written}")
    return 0


def cmd_diagnose(args: argparse.Namespace) -> int:
    from simulation.orchestrator.diagnose import report

    print(report(args.data_dir))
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
    # B2, the card batch (decisions/batch-b2.md); all off by default, so B1 replans as recorded.
    plan.add_argument("--after", choices=("B1",), default=None)
    plan.add_argument("--attack-repeats", type=int, default=1)
    plan.add_argument("--operator", choices=("2", "3", "mix"), default=None)
    plan.add_argument("--pilot", type=int, default=0)
    plan.add_argument("--part", choices=("all", "pilot", "rest", "new", "test"), default="all")
    plan.add_argument("--cards-file", type=Path, default=None)
    plan.add_argument("--first-run-number", type=int, default=None)
    plan.add_argument("--avoid-customers-from", type=Path, default=None)
    plan.add_argument("--probes", action="store_true")
    plan.add_argument(
        "--prior-world", type=Path, default=ROOT / "data" / "state" / "run_world.json"
    )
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
    # B2 (decisions/batch-b2.md): B1's merged run world, and B1's run folders (then the pilot's).
    run.add_argument("--prior-world", type=Path, default=None)
    run.add_argument("--carry-from", type=Path, nargs="+", default=[])
    run.set_defaults(func=cmd_run)
    merge = commands.add_parser("merge", help="combine outboxes into data/")
    merge.add_argument("outboxes", type=Path, nargs="+")
    # B2 goes to its own root, so v1's data/ (and its frozen split) never changes.
    merge.add_argument("--data-dir", type=Path, default=ROOT / "data")
    merge.set_defaults(func=cmd_merge)
    diagnose = commands.add_parser("diagnose", help="card-run outcomes, counts only")
    diagnose.add_argument("--data-dir", type=Path, required=True)
    diagnose.set_defaults(func=cmd_diagnose)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
