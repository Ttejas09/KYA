"""python kya.py registry: show the agent registry, or save it as a seed file (PLAN 1.8, p.14).

    python kya.py registry list               every agent, in words
    python kya.py registry card A0008         one agent's card, exactly as the bank stores it
    python kya.py registry write --out FILE   every card as one JSON list: the seed file

`list` is for people: who runs each agent, what it says it runs on, its key ids, and when it
was registered and revoked. `card` prints the JSON the gateway reads. `write` saves the seed
file that the bank's gateway (PLAN 1.9) and the state store (PLAN 2.6, item 5) load; check it
with `python kya.py validate --card FILE`.

The registry is built from simulation/registry/roster.py each time, so it can never drift from
the roster. No command ends in a Python traceback: problems are reported in words, exit code 1.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from common.agent_registry import AgentRegistry
from simulation.registry.roster import IST, ROSTER, TIME_FORMAT, agent_card, roster_cards

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def india_time_text(ms: int) -> str:
    """Milliseconds since 1970 -> '2026-11-18 23:10', in India time."""
    return (EPOCH + timedelta(milliseconds=ms)).astimezone(IST).strftime(TIME_FORMAT)


def cmd_list(_args: argparse.Namespace) -> int:
    for entry in ROSTER:
        card = agent_card(entry)
        lines = [
            f"{card['agent_id']}  {card['status']}",
            f"  Operator     {card['operator_id']}, {card['operator_name']}",
            f"  Declares     {card['declared_framework']} (a claim; the truth is only in labels)",
            f"  Registered   {india_time_text(card['registered_at'])} India time",
        ]
        if card["revoked_at"] is not None:
            lines.append(f"  Revoked      {india_time_text(card['revoked_at'])} India time")
        for key in card["keys"]:
            lines.append(f"  Key          {key['kid']}")
        lines.append(f"  Why          {entry.why}")
        print("\n".join(lines) + "\n")
    return 0


def cmd_card(args: argparse.Namespace) -> int:
    for card in roster_cards():
        if card["agent_id"] == args.agent:
            print(json.dumps(card, indent=2))
            return 0
    print(f"No agent {args.agent!r} in the registry. `python kya.py registry list` shows them all.")
    return 1


def cmd_write(args: argparse.Namespace) -> int:
    cards = roster_cards()
    # The same checks the bank makes when it loads the file, so a broken seed is never written.
    try:
        AgentRegistry(cards)
    except ValueError as error:
        print(f"Not written: {error}")
        return 1
    try:
        args.out.write_text(json.dumps(cards, indent=2) + "\n", encoding="utf-8")
    except OSError as error:
        print(f"Not written: could not write {args.out}: {error}")
        return 1
    print(f"Wrote {len(cards)} agent cards to {args.out}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python kya.py registry", description="Show the agent registry, or save it."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="every agent, in words").set_defaults(func=cmd_list)
    card = commands.add_parser("card", help="one agent's card as the bank stores it")
    card.add_argument("agent", help="the agent, e.g. A0008")
    card.set_defaults(func=cmd_card)
    write = commands.add_parser("write", help="save every card as the registry's seed file")
    write.add_argument("--out", type=Path, required=True, help="the file to write")
    write.set_defaults(func=cmd_write)
    return parser


def main(argv: list[str] | None = None) -> int:
    # Windows consoles default to a code page without some characters; print UTF-8 instead.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
