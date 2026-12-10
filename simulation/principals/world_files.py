"""The synthetic world on disk: `python kya.py world write | check` (PLAN 1.12).

The files are generated, never committed (data/state/world/ is git-ignored): every laptop makes
byte-identical copies from the seed, and simulation/tests/test_world.py pins their SHA-256, so a
change to the world can't slip in unnoticed.

    customers.json   300 customers: names, accounts, device keys (public halves), usual payees and
                     billers (each with the time it was saved), regular shops, the agents they take
                     up (the runs' plan), and "habits", the generator's settings
    payees.json      the people (with account opening times), shops and billers they pay
    history.jsonl    one session per line, 1 May to 31 Dec 2026, ordered by start (from 1 Nov,
                     the background the runs fall between); each has an end time, when the
                     after-session updaters see it
    profiles.json    each customer's profile as of 1 Nov 2026 (state store item 2)
    manifest.json    the seed, counts and each file's SHA-256

PLAN 2.6 turns these into state-store seed writes, each at its own time. Only timed facts are
seeded: device keys, saved payees and billers, the payee directory, account opening times, and
the history replayed session by session. Never seed "habits" or "agents" (the generator's plan:
take-ups reach into the runs), and never count a payee's payers from these files: that is the
payee-history lane's own job, from sessions as they happen.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from simulation.principals.history import build_history, profile_of
from simulation.principals.world import HISTORY_END, SEED, build_world, describe

ROOT = Path(__file__).resolve().parents[2]
WORLD_DIR = ROOT / "data" / "state" / "world"


def world_texts(seed: str = SEED) -> dict[str, str]:
    """Every world file's exact text, by name."""
    world = build_world(seed)
    history, one_offs = build_history(world)
    by_customer: dict[str, list] = {}
    for session in history:
        by_customer.setdefault(session["principal_id"], []).append(session)
    profiles = {
        c["principal_id"]: profile_of(
            c["principal_id"], by_customer.get(c["principal_id"], []), HISTORY_END
        )
        for c in world.customers
    }
    texts = {
        "customers.json": json.dumps(world.customers, indent=1) + "\n",
        "payees.json": json.dumps(
            {"people": world.people + one_offs, "shops": world.shops, "billers": world.billers},
            indent=1,
        )
        + "\n",
        "history.jsonl": "".join(json.dumps(s, separators=(",", ":")) + "\n" for s in history),
        "profiles.json": json.dumps(profiles, indent=1) + "\n",
    }
    manifest = {
        "seed": seed,
        **describe(world),
        "sessions": len(history),
        "payments": sum(len(s["payments"]) for s in history),
        "sha256": {name: hashlib.sha256(text.encode()).hexdigest() for name, text in texts.items()},
    }
    texts["manifest.json"] = json.dumps(manifest, indent=1) + "\n"
    return texts


def world_digest(texts: dict[str, str]) -> str:
    """One SHA-256 over every file, in name order: the number the test pins."""
    digest = hashlib.sha256()
    for name in sorted(texts):
        digest.update(name.encode() + b"\0" + texts[name].encode() + b"\0")
    return digest.hexdigest()


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="kya.py world", description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["write", "check"])
    parser.add_argument("--out", type=Path, default=WORLD_DIR)
    args = parser.parse_args(argv)
    texts = world_texts()
    if args.command == "write":
        args.out.mkdir(parents=True, exist_ok=True)
        for name, text in texts.items():
            (args.out / name).write_text(text, encoding="utf-8", newline="\n")
        print(texts["manifest.json"], end="")
        print(f"Wrote {len(texts)} files to {args.out}; world digest {world_digest(texts)}")
        return 0
    stale = [
        name
        for name, text in texts.items()
        if not (args.out / name).exists() or (args.out / name).read_text(encoding="utf-8") != text
    ]
    print("The world files match the seed." if not stale else f"Out of date: {', '.join(stale)}")
    return 1 if stale else 0


if __name__ == "__main__":
    raise SystemExit(main())
