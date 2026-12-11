"""`python kya.py train realism | actor-a` (PLAN 3.20, 2.8).

realism  the fitted generator's realism check: can a model tell copies from real train sessions?
         -> results/realism/realism.json
actor-a  fit actor model A (LightGBM on the base features), calibrate it on validation, run the
         leave-one-framework-out folds -> models/actor_a/, results/actor_a/

Both refuse to start if any session file changed since `kya.py dataset build`. They print
counts and metrics only, never text from a log.
"""

from __future__ import annotations

import argparse
import json
import sys

from training.dataset import DatasetChanged


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="kya.py train")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("realism", help="can a model tell generated sessions from real ones?")
    commands.add_parser("actor-a", help="fit and calibrate actor model A")
    args = parser.parse_args(argv)
    try:
        if args.command == "realism":
            from training.realism import realism_check

            result = realism_check()
            print(json.dumps(result, indent=1))
            return 0 if result["passed"] else 1
        from training.actor_model import train_actor_a

        print(json.dumps(train_actor_a(), indent=1))
        return 0
    except DatasetChanged as error:
        print(f"not trained: {error}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
