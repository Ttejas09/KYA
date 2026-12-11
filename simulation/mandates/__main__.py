"""python kya.py mandate: issue a signed mandate, or check one (PLAN 1.7, design p.11).

    python kya.py mandate issue --principal C0101 --agent A0008 --purpose utility_bill
        --text "Pay my CityPower bill" --action bill_payment --max-per-payment 5000
        --max-per-period 5000 --period month --max-per-day 1 --category utilities
        --payee bbps:citypower/123456789 --step-up-above 3000 --out mandate.json

    python kya.py mandate check mandate.json

`issue` plays the customer's phone. It asks the bank's agent registry about the agent first
(simulation/registry/): an agent that isn't registered, or was revoked, by the issue time gets
no mandate, and the key bound is the one on the agent's card (choose with --agent-key when the
card lists several). Then it signs with the customer's synthetic device key
(simulation/mandates/issue.py), writes the mandate to a file, and prints what was granted, in
words. Add --seed N and --issued-at to get exactly the same mandate every time.

`check` shows what the authority lane will find: is the mandate well formed, and does its
signature verify with the customer's device key? It finds the signing device from the key id
the mandate names, or uses --device. Change one character in the file and the check fails.
That's the point of signing it.

Neither command ever ends in a Python traceback: a bad path, an unreadable file or a date the
calendar can't hold is reported in words, with exit code 1 where the command failed.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from common.blast_radius import blast_radius
from common.contracts import MANDATE_SCHEMA_FILE, SCHEMA_FILES, load_schema, mandate_problems
from common.ed25519 import mandate_signature_valid, public_jwk
from common.reason_codes import format_inr
from simulation.mandates.issue import MandateTerms, agent_card_for_mandate, issue_mandate
from simulation.principals.device_keys import device_key, device_key_id
from simulation.registry.roster import seed_registry

# India has no daylight saving, so the fixed +05:30 offset is exact all year round.
IST = timezone(timedelta(hours=5, minutes=30))
# The start of event time. Times are printed as EPOCH plus a timedelta: pure arithmetic, good
# for any year up to 9999. datetime.fromtimestamp asks the operating system instead, and
# Windows refuses any time after the year 3000, which a well-formed mandate may still hold.
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
TIME_FORMAT = "%Y-%m-%d %H:%M"
DAY_MS = 24 * 60 * 60 * 1000
PER_PERIOD = {"day": "a day", "week": "a week", "month": "a month"}
# Customers in our simulation have a few devices each. `check` looks for the signing device
# among the first ten; --device reaches any other.
DEVICES_SEARCHED = 10


def india_time_ms(text: str) -> int:
    """'2026-12-09 10:00' in India time -> milliseconds since 1970 (UTC), like event times."""
    try:
        moment = datetime.strptime(text, TIME_FORMAT).replace(tzinfo=IST)
    except ValueError:
        message = f"use India time as YYYY-MM-DD HH:MM, not {text!r}"
        raise argparse.ArgumentTypeError(message) from None
    return int(moment.timestamp()) * 1000


def device_number(text: str) -> int:
    """A customer's device number: 1 for their first phone, 2 for the next, and so on."""
    if not text.isdigit() or int(text) < 1:
        raise argparse.ArgumentTypeError(f"device numbers start at 1, not {text!r}")
    return int(text)


def india_time_text(ms: int) -> str:
    """Milliseconds since 1970 -> '2026-12-09 10:00', in India time."""
    try:
        return (EPOCH + timedelta(milliseconds=ms)).astimezone(IST).strftime(TIME_FORMAT)
    except OverflowError:
        # The format sets no last date, so a well-formed mandate can end after the year 9999,
        # where Python's calendar stops. Say so in words instead of crashing.
        return f"{ms} ms since 1970 (after the year 9999)"


def signing_device(principal_id: str, key_id: str) -> int | None:
    """Which of this customer's first ten devices has this key id? None if none of them."""
    for device in range(1, DEVICES_SEARCHED + 1):
        if device_key_id(principal_id, device) == key_id:
            return device
    return None


def _money(amount: int, currency: str) -> str:
    return f"₹{format_inr(amount)}" if currency == "INR" else f"{amount} {currency}"


def describe(mandate: dict[str, Any]) -> str:
    """A well-formed mandate in words: what the customer confirms before their phone signs."""
    currency = mandate["currency"]
    payees = mandate["allowed_payees"]
    categories = mandate["allowed_merchant_categories"]
    step_up_above = mandate.get("step_up_above")
    limits = (
        f"{_money(mandate['max_amount_per_txn'], currency)} a payment, "
        f"{_money(mandate['max_total_per_period'], currency)} {PER_PERIOD[mandate['period']]}, "
        f"at most {mandate['max_txn_per_day']} payment(s) a day"
    )
    lines = [
        f"Mandate {mandate['mandate_id']} from customer {mandate['principal_id']}",
        f"  Signed by   device key {mandate['principal_key_id']}",
        f"  Agent       {mandate['agent_id']}, which must sign its requests with key "
        f"{mandate['agent_key_thumbprint']}",
        f"  Purpose     {mandate['purpose_code']}: {mandate['purpose_text']}",
        f"  Actions     {', '.join(mandate['permitted_actions'])}",
        f"  Limits      {limits}",
        # An empty payee list means any payee in the allowed categories (contracts/MANDATE.md).
        f"  Payees      {', '.join(payees) if payees else 'any payee (a broad mandate)'}",
        f"  Categories  {', '.join(categories) if categories else 'none: no merchant payments'}",
        "  Step-up     "
        + (
            f"the customer approves each payment above {_money(step_up_above, currency)}"
            if step_up_above is not None
            else "not set"
        ),
        f"  Valid       {india_time_text(mandate['valid_from'])} to "
        f"{india_time_text(mandate['expires_at'])}, India time",
        "  At risk     " + exposure_warning(mandate),
    ]
    return "\n".join(lines)


def exposure_warning(mandate: dict[str, Any]) -> str:
    """The blast radius (design p.16) in words, as the customer would see it before signing: the
    same figure the authority lane cites (common/blast_radius.py), as of the mandate's start."""
    radius = blast_radius(mandate, mandate["valid_from"])
    moved = _money(radius.movable_inr, mandate["currency"])
    if radius.bound:
        return f"up to {moved} could move before expiry, but only to the payees listed above"
    return f"WARNING: a broad mandate. If this agent were hijacked, {moved} could go to anyone"


def cmd_issue(args: argparse.Namespace) -> int:
    # Times: issued now unless told otherwise; valid from the issue time for --valid-days days.
    issued_at = args.issued_at if args.issued_at is not None else int(time.time() * 1000)
    valid_from = args.valid_from if args.valid_from is not None else issued_at

    # The agent and its key come from the bank's registry, as it stood at the issue time.
    # issue_mandate checks the agent again; asking here first gives the default key.
    registry = seed_registry()
    try:
        card = agent_card_for_mandate(registry, args.agent, issued_at)
    except ValueError as error:
        print(f"Not issued: {error}. `python kya.py registry list` shows every agent.")
        return 1
    agent_key = args.agent_key
    if agent_key is None:
        keys = [key["kid"] for key in card["keys"]]
        if len(keys) > 1:
            # During a key rotation the card lists old and new keys. Guessing could bind the
            # key the agent no longer signs with, so the customer must choose.
            print(
                f"Not issued: agent {args.agent} has {len(keys)} keys on its card"
                f" ({', '.join(keys)}); choose the one it signs with using --agent-key."
            )
            return 1
        agent_key = keys[0]

    terms = MandateTerms(
        agent_id=args.agent,
        agent_key_thumbprint=agent_key,
        purpose_code=args.purpose,
        purpose_text=args.text,
        permitted_actions=args.action,
        max_amount_per_txn=args.max_per_payment,
        max_total_per_period=args.max_per_period,
        period=args.period,
        max_txn_per_day=args.max_per_day,
        allowed_merchant_categories=args.category,
        allowed_payees=args.payee,
        valid_from=valid_from,
        expires_at=valid_from + args.valid_days * DAY_MS,
        step_up_above=args.step_up_above,
    )
    # --seed makes the mandate id and nonce repeatable (with --issued-at, the whole signed file).
    # The seed is mixed with the customer, device and agent: a bare random.Random(7) would give
    # every customer issued with --seed 7 the same mandate id, and counters kept per mandate
    # would add their payments together.
    rng = None
    if args.seed is not None:
        rng = random.Random(f"kya-mandate:{args.seed}:{args.principal}:{args.device}:{args.agent}")
    try:
        mandate = issue_mandate(
            args.principal,
            terms,
            issued_at=issued_at,
            registry=registry,
            device=args.device,
            rng=rng,
            mandate_id=args.mandate_id,
        )
    except ValueError as error:
        print(f"Not issued: {error}")
        return 1
    # A bad --out (a missing folder, a read-only drive) gets a message, not a traceback.
    try:
        args.out.write_text(json.dumps(mandate, indent=2, ensure_ascii=False) + "\n", "utf-8")
    except OSError as error:
        print(f"Not written: could not write {args.out}: {error}")
        return 1
    print(describe(mandate))
    print(f"Signed by customer {args.principal}'s device {args.device} and written to {args.out}")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    # ValueError covers bad UTF-8 and bad JSON. RecursionError covers a file nested too deep for
    # Python's reader ([[[[...]]]]). Either way the file gets a message, not a traceback.
    try:
        mandate = json.loads(args.file.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as error:
        print(f"Could not read {args.file}: {error}")
        return 1

    # 1. The format, exactly as the authority lane will check it (MANDATE_MALFORMED -> block).
    problems = mandate_problems(mandate)
    if problems:
        print("MALFORMED: the authority lane would block a payment carrying it.")
        for problem in problems[:20]:
            print(f"   - {problem}")
        return 1

    # 2. The signature. This command finds the key from the mandate's own principal_id, which
    # is fine for checking a file. The scorer must never do that: it uses the keys of the
    # session's own customer, or a mandate signed by anyone would "verify" (PLAN 2.9).
    principal_id = mandate["principal_id"]
    print(describe(mandate))
    device = args.device
    if device is None:
        # The mandate names its signing key (principal_key_id); find which of the customer's
        # devices that is. Naming a key proves nothing: the signature check below decides.
        device = signing_device(principal_id, mandate["principal_key_id"])
        if device is None:
            print(
                f"NOT SIGNED BY THIS CUSTOMER: key {mandate['principal_key_id']} isn't any of"
                f" customer {principal_id}'s device keys 1-{DEVICES_SEARCHED} (use --device for"
                " another): the authority lane would block a payment carrying it."
            )
            return 1
    public = public_jwk(device_key(principal_id, device))
    if not mandate_signature_valid(mandate, public):
        print(
            f"SIGNATURE DOES NOT VERIFY with customer {principal_id}'s device {device} key:"
            " the authority lane would block a payment carrying it."
        )
        return 1
    print(f"OK: well formed, and signed by customer {principal_id}'s device {device} key.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    # The allowed words come from the contract itself, so this tool can't drift from it.
    mandate_schema = load_schema(MANDATE_SCHEMA_FILE)["properties"]
    actions = load_schema(SCHEMA_FILES["base"])["$defs"]["action"]["enum"]

    parser = argparse.ArgumentParser(
        prog="python kya.py mandate", description="Issue a signed mandate, or check one."
    )
    commands = parser.add_subparsers(dest="command", required=True)

    issue = commands.add_parser("issue", help="issue a mandate signed by a customer's device key")
    issue.add_argument("--principal", required=True, help="the customer, e.g. C0101")
    issue.add_argument("--device", type=device_number, default=1, help="which device signs (1)")
    issue.add_argument("--agent", required=True, help="the one agent allowed, e.g. A0008")
    issue.add_argument(
        "--agent-key", help="the agent's key thumbprint (default: the one on its registry card)"
    )
    issue.add_argument("--purpose", required=True, choices=mandate_schema["purpose_code"]["enum"])
    issue.add_argument("--text", required=True, help="the purpose in the customer's words")
    issue.add_argument("--action", required=True, action="append", choices=actions)
    issue.add_argument("--max-per-payment", type=int, required=True, help="whole rupees")
    issue.add_argument("--max-per-period", type=int, required=True, help="whole rupees")
    issue.add_argument("--period", required=True, choices=mandate_schema["period"]["enum"])
    issue.add_argument("--max-per-day", type=int, required=True, help="payments a day")
    issue.add_argument("--category", action="append", default=[], help="merchant category")
    issue.add_argument("--payee", action="append", default=[], help="bound payee id (repeat)")
    issue.add_argument("--step-up-above", type=int, help="customer approves above this amount")
    issue.add_argument("--issued-at", type=india_time_ms, help="YYYY-MM-DD HH:MM (default now)")
    issue.add_argument("--valid-from", type=india_time_ms, help="default: the issue time")
    issue.add_argument("--valid-days", type=int, default=30, help="how long it lasts (30)")
    issue.add_argument("--seed", type=int, help="repeatable id and nonce (add --issued-at too)")
    issue.add_argument("--mandate-id", help="default: a new random id")
    issue.add_argument("--out", type=Path, required=True, help="file to write the mandate to")
    issue.set_defaults(func=cmd_issue)

    check = commands.add_parser("check", help="is a mandate file well formed and genuine?")
    check.add_argument("file", type=Path, help="the mandate file")
    check.add_argument(
        "--device", type=device_number, help="device key to use (default: the one it names)"
    )
    check.set_defaults(func=cmd_check)
    return parser


def main(argv: list[str] | None = None) -> int:
    # Windows consoles default to a code page without ₹; print UTF-8 so messages never crash.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
