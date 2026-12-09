"""CLI entry point for scripted bot smoke tests (K7)."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict

from actors.bots import BotSettings, run_http, run_playwright, run_selenium


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m actors.bots")
    parser.add_argument("--framework", choices=("httpx", "playwright", "selenium"), required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--stealth", action="store_true")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--mimicry-level", type=int, default=0)
    parser.add_argument("--bank-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()

    runners = {"httpx": run_http, "playwright": run_playwright, "selenium": run_selenium}
    settings = BotSettings(stealth=args.stealth, seed=args.seed, mimicry_level=args.mimicry_level)
    result = runners[args.framework](args.bank_url, args.task, settings)
    print(json.dumps(asdict(result), indent=2))
    return 0 if result.completed else 1


if __name__ == "__main__":
    raise SystemExit(main())
