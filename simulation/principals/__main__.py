"""python kya.py paysim: fetch PaySim and extract its shapes (PLAN 1.12).

    python kya.py paysim fetch     download from Kaggle into data/external/paysim/ (git-ignored)
                                   and write simulation/principals/paysim_source.json
    python kya.py paysim profile   read the CSV and write simulation/principals/paysim_profile.json

`fetch` needs no Kaggle account. `profile` checks the CSV's SHA-256 against
paysim_source.json first, so the committed profile always comes from exactly the file the
source record names. Both report problems in words, never a traceback.
"""

from __future__ import annotations

import argparse
import json
import sys

import httpx

from simulation.principals.paysim import RAW_DIR, SOURCE_FILE, fetch_paysim, sha256_of
from simulation.principals.paysim_profile import (
    PROFILE_FILE,
    extract_profile,
    read_paysim,
    write_profile,
)


def cmd_fetch() -> int:
    try:
        record = fetch_paysim()
    except (httpx.HTTPError, OSError, RuntimeError) as error:
        print(f"Couldn't fetch PaySim: {error}")
        return 1
    print(f"Fetched {record['csv']['name']}: {record['csv']['bytes']:,} bytes")
    print(f"  SHA-256 {record['csv']['sha256']}")
    print(f"Source recorded in {SOURCE_FILE.relative_to(SOURCE_FILE.parents[2])}")
    return 0


def cmd_profile() -> int:
    if not SOURCE_FILE.exists():
        print("No paysim_source.json yet: run `python kya.py paysim fetch` first.")
        return 1
    source = json.loads(SOURCE_FILE.read_text(encoding="utf-8"))
    csv_path = RAW_DIR / source["csv"]["name"]
    if not csv_path.exists():
        print(f"{csv_path} is missing: run `python kya.py paysim fetch` to download it again.")
        return 1
    print(f"Checking {csv_path.name} against the recorded SHA-256 ...")
    if sha256_of(csv_path) != source["csv"]["sha256"]:
        print("The CSV is not the file paysim_source.json names: fetch it again.")
        return 1
    print("Reading 6 million rows and extracting the shapes ...")
    profile = extract_profile(read_paysim(csv_path), source)
    write_profile(profile)
    print(f"Wrote {PROFILE_FILE.relative_to(PROFILE_FILE.parents[2])}")
    return 0


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows consoles (CONTEXT §7)
    parser = argparse.ArgumentParser(
        prog="python kya.py paysim", description=__doc__.split("\n")[0]
    )
    parser.add_argument("command", choices=["fetch", "profile"])
    args = parser.parse_args(argv)
    return cmd_fetch() if args.command == "fetch" else cmd_profile()


if __name__ == "__main__":
    sys.exit(main())
