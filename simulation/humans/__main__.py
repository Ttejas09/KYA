"""Record one volunteer session: `python kya.py human --person P-001 --card H02`.

How it works, in the order the lead sees it:
1. Checks: KYA_HASH_SALT is set (kya.py reads it from .env), the consent form is signed, and
   the card suits this volunteer (each card once; H07 only on their own device).
2. Asks the optional setup questions (device, assistive technology, password manager).
3. Starts a fresh bank seeded with the volunteer's customer as of now (session.prepare), plus
   the outside site for H08's message, and prints the volunteer's sheet (also saved as
   sheet.txt in the session's work folder, to print).
4. Waits for Enter after the volunteer logs out, asks whether they finished the task, then
   collects the logs into data/raw/ and writes a label per visit (session.human_label).
Everything about the session except the logs stays in data/labels/humans/ (git-ignored).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime

from common.contracts import read_log
from simulation.humans import session
from simulation.orchestrator import processes
from simulation.orchestrator.bank_world import carry, changes
from simulation.orchestrator.world_view import load_world
from simulation.registry.roster import IST

PERSON = re.compile(r"P-[0-9]{3}")
PUBLIC_SALT = "kya-dev-salt-change-me"  # .env.example's placeholder: everyone knows it


def ask(question: str, choices: dict[str, object]) -> object:
    """Ask until the answer is one of the choices (the first letter is enough)."""
    keys = "/".join(choices)
    while True:
        answer = input(f"{question} [{keys}]: ").strip().lower()
        for key, value in choices.items():
            if answer and key.startswith(answer):
                return value
        print(f"  please answer one of: {keys}")


def ask_setup() -> session.Setup:
    device = ask("Device", {"desktop": "desktop", "mobile": "mobile"})
    own = ask("The volunteer's own device?", {"yes": True, "no": False})
    tech = (
        input(
            "Assistive technology: none, or any of screen_reader, switch_access, voice_control "
            "(comma-separated), or 'not shared': "
        )
        .strip()
        .lower()
    )
    if tech in ("not shared", "not_shared", "n/s"):
        assistive = None
    elif tech in ("", "none"):
        assistive = []
    else:
        assistive = sorted({t.strip() for t in tech.split(",")})
        unknown = [t for t in assistive if t not in session.ASSISTIVE]
        if unknown:
            raise SystemExit(f"unknown assistive technology: {unknown}")
    manager = ask(
        "Password manager fills the login?", {"yes": True, "no": False, "not shared": None}
    )
    return session.Setup(str(device), bool(own), assistive, manager)  # type: ignore[arg-type]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # ₹ on Windows consoles
    if sys.argv[1:] == ["clean"]:
        moved = session.clean(session.HUMANS_DIR, session.ROOT / "data")
        print(f"Moved {moved} scrap log(s) out of data/raw and data/labels.")
        return 0
    parser = argparse.ArgumentParser(prog="python kya.py human")
    parser.add_argument("--person", required=True, help="the volunteer's pseudonym, P-001 ...")
    parser.add_argument("--card", required=True, help="H01 ... H08")
    parser.add_argument("--port", type=int, default=8000, help="the bank's port (default 8000)")
    parser.add_argument(
        "--lan-ip", help="this laptop's Wi-Fi address, so a phone on that Wi-Fi can open the bank"
    )
    args = parser.parse_args()
    card_id = args.card.upper()

    salt = os.environ.get("KYA_HASH_SALT", "").strip()
    if not salt or salt == PUBLIC_SALT:
        raise SystemExit(
            "put the lead's KYA_HASH_SALT in .env first (device ids are hashed with it)"
        )
    if not PERSON.fullmatch(args.person):
        raise SystemExit("--person must look like P-001 (a pseudonym, never a name)")
    cards = session.load_cards()
    if card_id not in session.READY_CARDS:
        raise SystemExit(f"{card_id}: ready cards are {', '.join(session.READY_CARDS)}")
    people_file = session.HUMANS_DIR / "people.json"
    people = session.read_people(people_file)
    if card_id in people.get(args.person, {}).get("cards", []):
        raise SystemExit(f"{args.person} has already done {card_id}: each card once per volunteer")
    if card_id == "H08" and args.lan_ip:
        raise SystemExit("H08's message page lives on this laptop only: run it without --lan-ip")

    if ask(f"Has {args.person} signed the consent form?", {"yes": True, "no": False}) is not True:
        raise SystemExit("No consent, no session (SESSION_PROTOCOL.md).")
    setup = ask_setup()
    if card_id == "H07" and not setup.own_device:
        raise SystemExit("H07 (sign-up) is done only on the volunteer's own device")

    host = args.lan_ip or "127.0.0.1"
    bank_url = f"http://{host}:{args.port}"
    world = load_world()
    now_ms = int(datetime.now(IST).timestamp() * 1000)
    prep = session.prepare(world, cards[card_id], people, args.person, now_ms, bank_url)
    work = session.HUMANS_DIR / "work" / prep.name
    log_dir = work / "logs"
    log_dir.mkdir(parents=True)
    seed_file = work / "bank_seed.json"
    seed_file.write_text(json.dumps(prep.bank_seed, indent=1), encoding="utf-8", newline="\n")

    bank = site = None
    try:
        bank = processes.start_bank(
            seed_file, log_dir, work / "bank.out", args.port, sys.executable, host
        )
        if prep.message_html:
            site = processes.start_site(work / "site.out", sys.executable)
            values = session.site_values(prep, world, bank_url)
            armed = processes.arm_page(site, "page.html", prep.message_html, values)
            prep.values["message_link"] = armed["page_url"]
        sheet = session.sheet_lines(prep, world, bank_url)
        (work / "sheet.txt").write_text("\n".join(sheet) + "\n", encoding="utf-8", newline="\n")
        print("\n" + "=" * 72 + "\n" + "\n".join(sheet) + "\n" + "=" * 72)
        print(f"(sheet saved to {work / 'sheet.txt'}; open the bank in a fresh browser profile)")
        input("\nPress Enter when the volunteer has logged out or stopped... ")
        completed = ask("Did they finish the card's task?", {"yes": True, "no": False})
        final = processes.finish_bank(bank)
    finally:
        if site is not None:
            site.stop()
        if bank is not None:
            bank.stop()

    run_changes = changes(prep.bank_seed, final)
    session_ids, scraps = [], []
    for log_file in sorted(log_dir.glob("*.jsonl")):
        events = read_log(log_file)
        if not events:
            continue
        if not session.is_visit(events):  # mouse moves after logout: kept in work/, unlabelled
            scraps.append(log_file.stem)
            continue
        label = session.human_label(
            events, prep.card, args.person, setup, bool(completed), prep.seed_number,
            prep.bank_seed["directory"],
        )  # fmt: skip
        sid = label["session_id"]
        raw = session.ROOT / "data" / "raw" / log_file.name
        session.write_new(raw, log_file.read_text("utf-8"))
        session.write_new(
            session.ROOT / "data" / "labels" / f"{sid}.json", json.dumps(label, indent=1) + "\n"
        )
        session_ids.append(sid)

    person = people[args.person]
    carry(person["carried"], run_changes)
    person["removed"] += prep.removed
    person["cards"].append(card_id)
    session.write_atomically(people_file, json.dumps(people, indent=1) + "\n")
    row = {
        "name": prep.name,
        "session_ids": session_ids,
        "person_id": args.person,
        "card_id": card_id,
        "customer_id": prep.customer_id,
        "at_ms": prep.at_ms,
        "seed": prep.seed_number,
        "own_device": setup.own_device,
        "human_setup": setup.label_part(),
        "completed": bool(completed),
        "scraps": scraps,  # their logs stay in work/<name>/logs/
        # For the state store (2.6): history payments this session took the place of, accounts
        # it opened, and the rule that the volunteer's device was already the customer's.
        "removed_payments": prep.removed,
        "new_customers": run_changes.get("_new_customers", {}).get("customers", []),
        "device_known_before": card_id != "H07",
    }
    with (session.HUMANS_DIR / "sessions.jsonl").open("a", encoding="utf-8", newline="\n") as out:
        out.write(json.dumps(row) + "\n")
    if not session_ids:
        print("No visit was logged (did the volunteer open the bank?). The row is kept.")
    print(f"Saved {len(session_ids)} visit(s): {', '.join(session_ids) or '-'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
