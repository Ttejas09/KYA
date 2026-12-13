"""Book 1, primers: what we took from PaySim, and how one shape becomes two Indian rupee levels.

This is the books' own script, not project code. It reads the two committed PaySim files
(simulation/principals/paysim_source.json and paysim_profile.json) and calls our own
draw_amount() at the pinned commit. The raw PaySim file is never read (it isn't in git).
Draws use a fixed seed, so every run prints the same amounts. It writes nothing.
"""

import json
import random
import sys
import textwrap
from pathlib import Path

from simulation.principals.rupees import KINDS, draw_amount, rupee_average

FOLDER = Path("simulation/principals")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    source = json.loads((FOLDER / "paysim_source.json").read_text(encoding="utf-8"))
    profile = json.loads((FOLDER / "paysim_profile.json").read_text(encoding="utf-8"))

    print("The source (paysim_source.json):")
    print(f"  dataset {source['dataset']}, licence {source['licence']}")
    print(f"  CSV {source['csv']['bytes']:,} bytes, SHA-256 {source['csv']['sha256'][:16]}…")
    print(f"  fetched {source['fetched_at']}")
    print(f"  raw file: {source['raw_location']}")

    rows = profile["rows"]
    print("\nWhat the profile keeps (paysim_profile.json):")
    print(f"  rows read: {rows['total']:,}")
    print("  columns never read:")
    print(
        textwrap.fill(
            profile["about"]["never_read"], 80, initial_indent="    ", subsequent_indent="    "
        )
    )
    for name in ("PAYMENT", "TRANSFER"):
        shape = profile["amounts"][name]
        print(
            f"  {name:8} {shape['count']:,} legitimate rows, median {shape['median']:,}"
            f" PaySim units, {len(shape['percentiles'])} percentiles"
        )
    histogram = profile["senders_per_transfer_receiver"]["histogram"]
    receivers = profile["senders_per_transfer_receiver"]["receivers"]
    print(
        f"  receivers of a TRANSFER: {receivers:,}; "
        f"with exactly 1 sender: {histogram['1'] / receivers:.1%}"
    )
    print(f"  hour of day: {len(profile['hour_counts']['TRANSFER'])} counts per kind")

    print("\nOne shape (TRANSFER), two Indian levels: five draws each, seed 7:")
    for kind in ("upi_p2p", "neft"):
        rng = random.Random(7)
        draws = [draw_amount(kind, rng) for _ in range(5)]
        shown = ", ".join(f"₹{amount:,.0f}" for amount in draws)
        print(
            f"  {kind:8} ({KINDS[kind].paysim_type}, average ₹{rupee_average(kind):,.0f}): {shown}"
        )


if __name__ == "__main__":
    main()
