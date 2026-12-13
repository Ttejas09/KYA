"""`python kya.py train realism | actor-a | fusion | goals` (PLAN 3.20, 2.8, 2.12, 3.7).

realism  the fitted generator's realism check: can a model tell copies from real train sessions?
         -> results/realism/realism.json
actor-b  fit actor model B (base + extended features, decisions with extended telemetry)
         -> models/actor_b/, results/actor_b/
novelty  conformal novelty over model A's and B's probabilities, calibrated on validation,
         checked on the leave-one-framework-out folds -> models/novelty/, results/novelty/
actor-a  fit actor model A (LightGBM on the base features), calibrate it on validation, run the
         leave-one-framework-out folds -> models/actor_a/, results/actor_a/
fusion   replay train + validation through the lanes in time order, fit the bounded logistic
         regression, calibrate it on validation -> models/fusion/, results/fusion/;
         --dataset v2: on dataset v2, behind a gate -> models/fusion_v2/, results/fusion_v2/
goals    fit one Markov model of page moves per goal on legitimate train sessions, choose the
         drift margin on validation -> models/goals/ (model, card)

All refuse to start if any session file changed since `kya.py dataset build`. All print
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
    commands.add_parser("actor-b", help="fit and calibrate actor model B (base + extended)")
    commands.add_parser("novelty", help="conformal novelty over models A and B (MAPIE)")
    fusion = commands.add_parser("fusion", help="fit and calibrate fusion over the evidence ledger")
    fusion.add_argument(
        "--dataset",
        choices=("v1", "v2"),
        default="v1",
        help="v2: retrain on dataset v2 behind the gate -> models/fusion_v2/ (batch-b2.md)",
    )
    commands.add_parser("goals", help="fit the goal-drift Markov models")
    args = parser.parse_args(argv)
    try:
        if args.command == "realism":
            from training.realism import realism_check

            result = realism_check()
            print(json.dumps(result, indent=1))
            return 0 if result["passed"] else 1
        if args.command == "goals":
            from training.goals import train_goals

            print(json.dumps(train_goals(), indent=1))
            return 0
        if args.command == "fusion" and args.dataset == "v2":
            from training.fusion_v2 import train_fusion_v2

            print(json.dumps(train_fusion_v2(), indent=1))
            return 0
        if args.command == "fusion":
            from training.fusion import train_fusion

            print(json.dumps(train_fusion(), indent=1))
            return 0
        if args.command == "actor-b":
            from training.actor_b import train_actor_b

            print(json.dumps(train_actor_b(), indent=1))
            return 0
        if args.command == "novelty":
            from training.novelty import train_novelty

            print(json.dumps(train_novelty(), indent=1))
            return 0
        from training.actor_model import train_actor_a

        print(json.dumps(train_actor_a(), indent=1))
        return 0
    except DatasetChanged as error:
        print(f"not trained: {error}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
