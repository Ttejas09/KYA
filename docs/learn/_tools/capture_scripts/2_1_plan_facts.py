"""Book 2, chapter 2.1: facts the run plan is built on, printed by our own functions.

The books' own read-only script. It reads no plan, card, world file or run folder: it calls the
pure functions in simulation/orchestrator/plan.py and bank_world.py with made-up arguments (batch
seed "B1", run numbers) and reads the contract's example seed.
"""

import json
import sys
from datetime import datetime
from pathlib import Path

from simulation.orchestrator.bank_world import new_customer_numbers_from
from simulation.orchestrator.plan import WINDOWS, frameworks_in, run_rng, run_seed, window_bounds
from simulation.principals.world import HISTORY_END
from simulation.registry.roster import IST


def day(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, IST).strftime("%d %b %Y %H:%M")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    print("The windows (plan.WINDOWS), in India time:")
    for name, _start, _end in WINDOWS:
        start, end = window_bounds(name)
        days = (end - start) / 86_400_000
        print(f"  {name:10} {day(start)} -> {day(end)}  {days:4.1f} days  {frameworks_in(name)}")

    seed = json.loads(Path("contracts/examples/bank_seed.example.json").read_text("utf-8"))
    at = seed["clock_start_ms"]
    window = next(n for n, _s, _e in WINDOWS if window_bounds(n)[0] <= at < window_bounds(n)[1])
    print(f"\nThe example seed's clock_start_ms {at} = {day(at)} (window: {window})")

    print("\nEach run's own seed and Random (batch seed 'B1'):")
    for number in (1, 2):
        run_id = f"R-{number:05d}"
        draws = [round(run_rng("B1", run_id).random(), 6) for _ in range(2)]
        print(f"  run {number}: label seed {run_seed('B1', run_id)}, first draw {draws}")

    print("\nWhere each bank numbers its sign-ups (contract 1.15.0):")
    for number in (1, 2, 364, 7999):
        first = new_customer_numbers_from(f"R-{number:05d}", HISTORY_END)
        print(f"  run {number:>4}: C{first} to C{first + 99}")
    one_day_in = HISTORY_END + 86_400_000
    print(
        f"  a volunteer session one day after 1 Nov: C{new_customer_numbers_from('HS', one_day_in)}"
    )


if __name__ == "__main__":
    main()
