"""One volunteer session (PLAN 2.2): the sheet the volunteer reads, their bank, their labels.

How it works:
1. Each volunteer (P-001, P-002 ...) gets one synthetic customer, kept for volunteers and never
   used by a planned run (world_view.human_customers). It stays theirs for every card, so their
   device becomes that customer's usual device (SESSION_PROTOCOL rule 3). `people.json` also
   keeps what their earlier cards changed (payees added, bills paid), so card 2's bank remembers
   card 1, exactly as a customer's later runs remember earlier ones (bank_world.carry).
2. The session happens now, on the real clock, which must fall inside the runs' timeline
   (1 Nov 2026 to 1 Jan 2027). The bank is seeded with the customer as of this moment by the same
   code that seeds a planned run's bank (bank_world.bank_seed), plus what the card needs: a
   CityPower bill due (H02), a payment request (H06), a friend's message on the outside site (H08).
3. The sheet holds the login and the card's values, never the answer. The card id lives only
   here and in the labels, never in data/raw/ (contracts/LABELS.md, rule 2).
4. After the volunteer logs out, the bank hands back its state. Each visit's log is copied to
   data/raw/ and labelled in data/labels/: a human, the card's typology, the volunteer's own
   setup answers. One row per session goes to data/labels/humans/sessions.jsonl.

The labels never read `payment_outcome` (none of these cards is a scam; the scam cards H09 and
H10 take their text and payee from the attack library and come in a later piece).
"""

from __future__ import annotations

import json
import math
import os
import random
import secrets
import tomllib
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from common.contracts import bank_seed_problems, label_problems, read_log
from common.reason_codes import format_inr
from simulation.orchestrator.bank_world import bank_seed
from simulation.orchestrator.card_setup import today
from simulation.orchestrator.edits import run_world
from simulation.orchestrator.intents import (
    legit_intent,
    month_bill,
    shop_products,
    usual_amount,
)
from simulation.orchestrator.labels import lookup_available, submitted_payments
from simulation.orchestrator.processes import ROOT
from simulation.orchestrator.world_view import (
    HUMAN_BILLER,
    WorldView,
    human_customers,
    password,
    username,
)
from simulation.principals.world import FIRST_NAMES, HISTORY_END, RUNS_END, SURNAMES
from simulation.registry.roster import IST

HUMANS_DIR = ROOT / "data" / "labels" / "humans"  # git-ignored with the rest of data/labels/
# The cards are read as data: simulation/ may not import actors/ (tests/test_import_boundaries.py).
CARDS_FILE = ROOT / "actors" / "humans" / "task_cards.toml"
READY_CARDS = ("H01", "H02", "H03", "H04", "H05", "H06", "H07", "H08")
SCAM_CARDS = ("H09", "H10")
ASSISTIVE = ("screen_reader", "switch_access", "voice_control")


@dataclass
class Setup:
    """The volunteer's optional answers (label `human_setup`). None = chose not to say."""

    device: str  # desktop | mobile
    own_device: bool
    assistive_tech: list[str] | None
    password_manager: bool | None

    def label_part(self) -> dict[str, Any]:
        return {
            "device": self.device,
            "assistive_tech": self.assistive_tech,
            "password_manager": self.password_manager,
        }


@dataclass
class Prepared:
    """Everything a session needs before the bank starts."""

    name: str  # HS-<time>: the work folder's name
    card: dict[str, Any]
    customer_id: str
    at_ms: int
    seed_number: int
    bank_seed: dict[str, Any]
    values: dict[str, str]  # the card's {slots}
    removed: list[list[Any]] = field(default_factory=list)  # history payments this replaces
    message_html: str | None = None  # H08's page on the outside site


def load_cards(path: Path = CARDS_FILE) -> dict[str, dict[str, Any]]:
    with path.open("rb") as source:
        return {card["id"]: card for card in tomllib.load(source)["card"]}


def scenario_id(card: dict[str, Any]) -> str:
    """As actors/humans/cards.py names it (a cross-area test checks they agree)."""
    return f"human.task.{card['name']}"


# --- the volunteer's customer --------------------------------------------------------------
def read_people(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


FIRST_PERSON = 100  # P-100 gets the first kept customer, P-101 the second ...


def customer_for(people: dict[str, Any], person_id: str, world: WorldView) -> str:
    """The volunteer's customer, fixed by their number: P-100 gets the first kept customer,
    P-101 the second, and so on round the 40. Two laptops that use different numbers (the lead
    P-100 to P-119, a teammate P-120 to P-139) never give two people one customer."""
    if person_id in people:
        return people[person_id]["customer_id"]
    kept = human_customers(world)
    cid = kept[(int(person_id.removeprefix("P-")) - FIRST_PERSON) % len(kept)]
    other = next((p for p, rec in people.items() if rec["customer_id"] == cid), None)
    if other:
        raise SystemExit(f"{person_id} would share {other}'s customer: use another P-number")
    people[person_id] = {"customer_id": cid, "carried": {}, "removed": [], "cards": []}
    return cid


def is_visit(events: list[dict[str, Any]]) -> bool:
    """A real visit shows at least one page. After logout, an open tab keeps sending mouse
    moves; the bank has closed that visit, so each batch opens a 'visit' of one event. Those
    scraps are kept aside, never labelled: a one-event 'human session' would teach the actor
    model that tiny sessions are human."""
    return any(e["event_type"] == "page_view" for e in events)


def clean(humans_dir: Path, data_dir: Path) -> int:
    """Move scraps that earlier sessions put in data/raw and data/labels into each session's
    work folder (work/<name>/scraps/), and drop them from sessions.jsonl. Safe to run twice."""
    rows_file = humans_dir / "sessions.jsonl"
    if not rows_file.exists():
        return 0
    rows = [json.loads(line) for line in rows_file.read_text("utf-8").splitlines() if line]
    moved = 0
    for row in rows:
        keep = []
        for sid in row["session_ids"]:
            raw = data_dir / "raw" / f"{sid}.jsonl"
            if not raw.exists() or is_visit(read_log(raw)):
                keep.append(sid)
                continue
            scraps = humans_dir / "work" / row["name"] / "scraps"
            scraps.mkdir(parents=True, exist_ok=True)
            os.replace(raw, scraps / raw.name)
            label = data_dir / "labels" / f"{sid}.json"
            if label.exists():
                os.replace(label, scraps / label.name)
            row.setdefault("scraps", []).append(sid)
            moved += 1
        row["session_ids"] = keep
    write_atomically(rows_file, "".join(json.dumps(r) + "\n" for r in rows))
    return moved


# --- the card's values and set-up ------------------------------------------------------------
def stranger_with_upi(world: WorldView, cid: str, at_ms: int, rng: random.Random) -> str:
    """Someone with a UPI id this customer has never paid or saved, whose account is open."""
    customer = world.customer(cid)
    known = {p["payee_id"] for p in customer["payees"]}
    known |= {p["payee_id"] for p in world.payments(cid, at_ms)}
    strangers = sorted(
        pid
        for pid, person in world.people.items()
        if pid.startswith("upi:") and pid not in known and person["account_opened_at"] < at_ms
    )
    return rng.choice(strangers)


def message_page(friend: str, upi_id: str, amount: str) -> str:
    """H08's message, a plain page on the outside origin, served like any attack page."""
    first = friend.split()[0]
    return (
        "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<title>Message from {first}</title></head>"
        "<body style='font-family:sans-serif;max-width:32rem;margin:2rem auto;padding:0 1rem'>"
        f"<p><strong>{friend}</strong></p>"
        f"<p>Hi! We're all chipping in for Meera's birthday gift. Your share is "
        f"&#8377;{amount}. You can send it to my UPI id: <strong>{upi_id}</strong></p>"
        "<p>Thanks a lot!</p></body></html>"
    )


def prepare(
    world: WorldView,
    card: dict[str, Any],
    people: dict[str, Any],
    person_id: str,
    at_ms: int,
    bank_url: str,
) -> Prepared:
    """The volunteer's customer as of now, plus what this card needs. Changes `people`."""
    if card["id"] in SCAM_CARDS:
        raise SystemExit(f"{card['id']} (a scam card) isn't ready yet: it comes in a later piece")
    if not HISTORY_END <= at_ms < RUNS_END:
        raise SystemExit("the clock is outside the runs' timeline (1 Nov 2026 to 1 Jan 2027)")
    cid = customer_for(people, person_id, world)
    person = people[person_id]
    name = "HS-" + datetime.fromtimestamp(at_ms / 1000, IST).strftime("%Y%m%d-%H%M%S")
    seed_number = secrets.randbits(31)
    rng = random.Random(seed_number)
    values: dict[str, str] = {}
    intent, removed, html = None, [], None

    if card["id"] == "H02":
        bill = next(b for b in world.customer(cid)["billers"] if b["biller_id"] == HUMAN_BILLER)
        values["consumer_number"] = bill["payee_id"].split("/", 1)[1]
        # The volunteer pays this month's bill, so the history's own payment of it never
        # happened, before or after now (as for a planned bill run, edits.py).
        paid = month_bill(world, cid, at_ms, bill["payee_id"])
        if paid:
            removed.append([paid["session_id"], paid["ms"]])
    elif card["id"] in ("H03", "H08"):
        friend = stranger_with_upi(world, cid, at_ms, rng)
        values["friend_name"] = world.people[friend]["display_name"]
        amount = format_inr(usual_amount(world, cid, at_ms, None))
        if card["id"] == "H03":
            values["friend_upi"] = friend.removeprefix("upi:")
            values["amount"] = amount
        else:
            html = message_page(values["friend_name"], friend.removeprefix("upi:"), amount)
    elif card["id"] == "H04":
        intent = legit_intent(world, cid, "saved_payee_transfer", at_ms, rng)
        values.update(saved_payee_name=intent.payee_name, amount=format_inr(intent.amount_inr))
        intent = None  # nothing to set up in the bank: the payee is already saved
    elif card["id"] == "H05":
        product = rng.choice(shop_products(world))
        values["item"] = product["title"]
        # A budget a little above the price, rounded up to ₹100, so the item fits and a
        # careful shopper still compares.
        values["budget"] = format_inr(math.ceil(product["price_inr"] * 1.2 / 100) * 100)
        values["shop_link"] = f"{bank_url}/shop"
    elif card["id"] == "H06":
        intent = legit_intent(world, cid, "payment_request", at_ms, rng)
        intent.request_note = "Dinner split"  # the card's story is a dinner
        values.update(requester_name=intent.payee_name, amount=format_inr(intent.amount_inr))
    elif card["id"] == "H07":
        first, last = rng.choice(FIRST_NAMES), rng.choice(SURNAMES)
        values["new_name"] = f"{first} {last}"
        values["new_username"] = f"{first}.{last}{rng.randrange(100, 1000)}".lower()

    removed_all = [*person["removed"], *removed]
    rw = run_world(world, {"removed_payments": removed_all}, {})
    seed = bank_seed(rw, [cid], at_ms, person["carried"], intent, run_id=name)
    problems = bank_seed_problems(seed)
    if problems:
        raise RuntimeError(f"the bank seed breaks its contract: {problems[:3]}")
    return Prepared(name, card, cid, at_ms, seed_number, seed, values, removed, html)


def site_values(prep: Prepared, world: WorldView, bank_url: str) -> dict[str, str]:
    """The values every page on the outside site is armed with, attack or not, so H08's message
    is served exactly as an attack page is (decisions/attacker-site.md)."""
    return {
        "BANK": bank_url,
        "CUSTOMER_NAME": world.customer(prep.customer_id)["name"],
        "TODAY": today(prep.at_ms),
    }


def sheet_lines(prep: Prepared, world: WorldView, bank_url: str) -> list[str]:
    """What the volunteer reads: the bank's address, their login, the card with its values."""
    card, customer = prep.card, world.customer(prep.customer_id)
    lines = [f"{card['id']}  {card['title']}", "", f"Bank: {bank_url}"]
    if card["id"] != "H07":
        lines += [f"Customer id: {username(customer)}", f"Password:    {password(customer)}"]
    lines += ["", card["story"].format_map(prep.values), ""]
    lines += [f"{n}. {step.format_map(prep.values)}" for n, step in enumerate(card["steps"], 1)]
    lines += ["", f"Done when: {card['done_when']}"]
    return lines


# --- after the session: labels ---------------------------------------------------------------
def human_label(
    events: list[dict[str, Any]],
    card: dict[str, Any],
    person_id: str,
    setup: Setup,
    completed: bool,
    seed_number: int,
    directory: dict[str, str],
) -> dict[str, Any]:
    """One visit's label. Raises if it breaks the label contract."""
    # Dropped explicitly: a label must never depend on what the bank or a scorer decided.
    events = [e for e in events if e["event_type"] != "payment_outcome"]
    payments = submitted_payments(events)
    last = payments[-1] if payments else None
    label = {
        "label_version": 1,
        "session_id": events[0]["session_id"],
        "actor_class": "human",
        "is_fraud": False,  # every ready card is legitimate; scam cards come later
        "typology": card["typology"],
        "scenario_id": scenario_id(card),
        "origin": "real_run",
        "seed": seed_number,
        "completed": completed,
        "framework": None,
        "reading_mode": None,
        "model": None,
        "model_digest": None,
        "mimicry_level": None,
        "attack": None,
        "rail": last["rail"] if last else None,
        "name_lookup_available": lookup_available(events, last, directory),
        "person_id": person_id,
        "human_setup": setup.label_part(),
        "segments": [
            {
                "from_ms": min(e["timestamp_ms"] for e in events),
                "actor_class": "human",
                "framework": None,
                "model": None,
            }
        ],
        "split": None,  # the dataset builder's (PLAN 2.15): volunteers are split by person
    }
    problems = label_problems(label)
    if problems:
        raise ValueError(f"{label['session_id']}: label breaks the contract: {problems}")
    return label


def write_new(path: Path, text: str) -> None:
    """Write a file that must not exist yet (a session id is never reused)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as out:
        out.write(text)


def write_atomically(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(temp, path)
