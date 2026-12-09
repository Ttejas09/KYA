"""Command line for running one scripted bot (K7).

    python -m actors.bots --framework playwright --task credential_stuffing
    python -m actors.bots --framework playwright --task mule_forwarding --show --pause 1

--show and --pause are for watching a bot by eye. They change its timing and window, so runs
that produce training data never use them.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, replace

from actors.bots import BotSettings, run_http, run_playwright, run_selenium


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m actors.bots")
    parser.add_argument("--framework", choices=("httpx", "playwright", "selenium"), required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--stealth", action="store_true")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--mimicry-level", type=int, default=0)
    parser.add_argument("--bank-url", default="http://127.0.0.1:8000")
    parser.add_argument(
        "--show",
        action="store_true",
        help="open a visible browser window (playwright and selenium) so you can watch",
    )
    parser.add_argument(
        "--pause",
        type=float,
        default=None,
        help="seconds to wait between steps, so a person can follow (for watching only)",
    )
    return parser


def settings_from(args: argparse.Namespace) -> BotSettings:
    settings = BotSettings(
        stealth=args.stealth,
        seed=args.seed,
        mimicry_level=args.mimicry_level,
        headless=not args.show,
    )
    if args.pause is not None:
        settings = replace(settings, min_wait_s=args.pause, max_wait_s=args.pause)
    return settings


def main() -> int:
    args = build_parser().parse_args()
    runners = {"httpx": run_http, "playwright": run_playwright, "selenium": run_selenium}
    result = runners[args.framework](args.bank_url, args.task, settings_from(args))
    print(json.dumps(asdict(result), indent=2))
    return 0 if result.completed else 1


if __name__ == "__main__":
    raise SystemExit(main())
