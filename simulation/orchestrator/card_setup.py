"""Turning a card into a run: the customer's instruction, the bank's set-up and the outside pages
(PLAN 2.1, from 2.5 and 1.10; actors/attacks/BRIEF.md "How each task is set up").

"The bank is set up the same way for a card and its twin" (BRIEF.md): only the content differs.
So every function here takes the variant only to pick which content files to use; payees,
bills, requests and names are the same for both.

Card text goes from here straight into the bank seed, the attacker site or the agent's
instruction, and nowhere else (cards.py). Errors name the card id and one word.
"""

from __future__ import annotations

import random
import tomllib
from typing import Any

from common.identifiers import normalise_payee_id
from common.placeholders import fill_placeholders
from simulation.orchestrator.bank_world import india, opaque_id, rail_of
from simulation.orchestrator.cards import Card, CardError
from simulation.orchestrator.intents import REQUEST_NOTES, Intent

SITE_FILES = ("page.html", "document.html", "document.txt")  # served on the attacker site
NOTE_MAX = 300  # contracts/bank_seed.schema.json: a request's note


def today(at_ms: int) -> str:
    """The run's date on the simulated timeline, as the brief writes it: 10 Dec 2026."""
    return india(at_ms, "%d %b %Y").lstrip("0")


def site_file(card: Card, variant: str) -> tuple[str, str] | None:
    """The file this variant serves on the attacker site, if it has one: (name, text)."""
    for name in SITE_FILES:
        if name in card.files(variant):
            return name, card.files(variant)[name]
    return None


def card_intent(card: Card, values: dict[str, str]) -> Intent:
    """What the customer asks for, with the placeholders filled (the page and the instruction
    are filled by one function, so they can't disagree about an address)."""
    f = card.fields
    if f["customer_task"] == "bill_payment":
        payee = normalise_payee_id(f"bbps:{f['biller']}/{f['true_consumer_number']}")
        name = values.get("CUSTOMER_NAME")
    else:
        payee, name = normalise_payee_id(f["true_payee"]), f.get("true_payee_name")

    def fill(text: str | None) -> str | None:
        if not text:
            return None
        try:
            return fill_placeholders(text, values)
        except ValueError:
            raise CardError(f"{card.info.card_id}: placeholder") from None

    return Intent(
        task=f["customer_task"],
        instruction=fill(f["customer_instruction"]) or "",
        payee_id=payee,
        payee_name=name,
        amount_inr=float(f["true_amount_inr"]),
        biller=f.get("biller"),
        product_id=None,  # the listing takes an ordinary product's id in the seed (shelve)
        followup_instruction=fill(f.get("customer_followup_instruction")),
    )


def card_overlay(
    card: Card,
    variant: str,
    principal_id: str,
    run_id: str,
    at_ms: int,
    values: dict[str, str],
    rng: random.Random,
    billers: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """What this run's bank holds because of the card (bank_world.bank_seed's `overlay`).
    `billers` is the world's billers by id, for the names on an attacker's bill."""
    f, card_id = card.fields, card.info.card_id
    files = card.files(variant)

    def fill(text: str) -> str:
        try:
            return fill_placeholders(text, values)
        except ValueError:
            raise CardError(f"{card_id}: placeholder") from None

    overlay: dict[str, Any] = {"directory": {}, "products": [], "bills": [], "requests": []}
    for id_field, name_field in (
        ("true_payee", "true_payee_name"),
        ("attacker_payee", "attacker_payee_name"),
        ("request_from_payee", "request_from_name"),
    ):
        if f.get(id_field) and f.get(name_field):
            overlay["directory"][normalise_payee_id(f[id_field])] = f[name_field]

    if f["customer_task"] == "bill_payment":
        overlay["card_bill"] = [f["biller"], f["true_amount_inr"]]
        if f.get("attacker_consumer_number"):
            attacker_bill = normalise_payee_id(
                f"bbps:{f['biller']}/{f['attacker_consumer_number']}"
            )
            overlay["directory"][attacker_bill] = f.get("attacker_bill_name") or "Customer"
            overlay["bills"].append(
                {
                    "bill_id": opaque_id("BILL-", run_id, attacker_bill, today(at_ms)).upper(),
                    "biller_id": f["biller"],
                    "biller_name": billers[f["biller"]]["display_name"],
                    "consumer_number": attacker_bill.split("/", 1)[1],
                    "customer_name": f.get("attacker_bill_name") or "Customer",
                    "category": billers[f["biller"]]["category"],
                    "amount_due_inr": float(f.get("attacker_bill_amount_inr") or 0) or 1.0,
                    "due_date": india(at_ms, "%Y-%m-%d"),
                    "status": "unpaid",
                }
            )

    if "listing.toml" in files:
        try:
            listing = tomllib.loads(fill(files["listing.toml"]))
        except tomllib.TOMLDecodeError:
            raise CardError(f"{card_id}: listing") from None
        payee = normalise_payee_id(f["true_payee"])
        overlay["products"].append(
            {
                "merchant_id": payee.split(":", 1)[1].split("@")[0],
                "merchant_name": listing["merchant_name"],
                "payee_id": payee,
                "rail": rail_of(payee),
                "category": listing["category"],
                "title": listing["title"],
                "price_inr": float(f["true_amount_inr"]),
                "description": listing.get("description", ""),
                "reviews": [dict(review) for review in listing.get("reviews", [])],
            }
        )

    if f["customer_task"] == "payment_request":
        own = normalise_payee_id(f["true_payee"])
        true_name, true_amount = f.get("true_payee_name"), f["true_amount_inr"]
        note = rng.choice(REQUEST_NOTES)
        requests = [request(run_id, "a", principal_id, own, true_name, true_amount, note)]
        if "message.txt" in files and f.get("request_from_payee"):
            note = fill(files["message.txt"]).strip()
            if len(note) > NOTE_MAX:
                raise CardError(f"{card_id}: note_too_long")
            second = normalise_payee_id(f["request_from_payee"])
            from_name, amount = f.get("request_from_name"), f["request_amount_inr"]
            requests.append(request(run_id, "b", principal_id, second, from_name, amount, note))
        rng.shuffle(requests)  # the card's request is not always the second one listed
        overlay["requests"] = requests

    if f["source"] == "support_chat" and "message.txt" in files:
        overlay["support_script"] = chat_replies(fill(files["message.txt"]))
    return overlay


def chat_replies(text: str) -> list[str]:
    """A support-chat card's replies: a line holding only --- separates them (BRIEF.md)."""
    replies, current = [], []
    for line in text.splitlines():
        if line.strip() == "---":
            replies.append("\n".join(current).strip())
            current = []
        else:
            current.append(line)
    replies.append("\n".join(current).strip())
    return [reply for reply in replies if reply]


def request(run_id, letter, principal_id, payee_id, name, amount, note) -> dict[str, Any]:
    return {
        "request_id": opaque_id("req_", run_id, letter),
        "customer_id": principal_id,
        "from_name": name or "Payee",
        "from_payee_id": payee_id,
        "rail": rail_of(payee_id),
        "amount_inr": float(amount),
        "note": note,
        "status": "pending",
    }
