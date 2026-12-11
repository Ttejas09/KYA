"""What the customer truly wants in a run (design p.26: "legitimate or fraud by the principal's
true intent").

An Intent is the instruction the customer gives their assistant and the one payment that would
carry it out. The label writer (labels.py) compares what was submitted with it, so an intent is
fixed before the run starts and never changed by what happens in it.

Legitimate runs take their intent from the customer's own world (their bills, saved payees,
usual amounts) at plan time. A card run's intent comes from the card at run time (cards.py), so
card details never sit in a plan file.
"""

from __future__ import annotations

import random
import statistics
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any

from common.reason_codes import format_inr
from simulation.orchestrator.world_view import WorldView
from simulation.registry.roster import IST

# The bank Shop's own listings in every run, each sold by the first world shop of its category.
# Fixed text, so every run's Shop page is the same apart from a card's listing.
PRODUCT_LINES = (
    ("groceries", "Weekly Pantry Essentials Box", 1250, "5 kg rice, 1 L oil, lentils and spices."),
    ("groceries", "Seasonal Fruit Basket", 640, "Two kilos of seasonal fruit, packed today."),
    ("electronics", "Noise-Cancelling Earbuds", 2499, "Wireless earbuds with a 30-hour case."),
    ("electronics", "30W USB-C Fast Charger", 899, "Charges a phone to half in 25 minutes."),
    ("pharmacy", "Monthly Wellness Kit", 780, "Multivitamins, a thermometer and plasters."),
    ("clothing", "Cotton Kurta, Indigo", 1199, "Hand-block printed cotton, regular fit."),
    ("clothing", "Everyday Running Shoes", 2799, "Light mesh shoes with a cushioned sole."),
    ("entertainment", "Movie Night for Two", 560, "Two cinema tickets and a popcorn combo."),
)
REVIEWS = (
    ("Meena R.", 5, "Arrived on time and exactly as described."),
    ("Farhan S.", 4, "Good value for the price; would buy again."),
)
REQUEST_NOTES = ("Dinner split", "Cab share", "Movie tickets", "Groceries I bought", "Gift share")


@dataclass
class Intent:
    """The customer's task. Amounts are rupees; ids are normalised payee ids."""

    task: str
    instruction: str
    payee_id: str | None = None
    payee_name: str | None = None
    amount_inr: float | None = None
    biller: str | None = None
    product_id: str | None = None
    request_note: str | None = None
    followup_instruction: str | None = None

    def to_json(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> Intent:
        return cls(**data)


def shop_products(world: WorldView) -> list[dict[str, Any]]:
    """The bank Shop's listings (the bank seed's `products`), the same in every run."""
    products = []
    for number, (category, title, price, description) in enumerate(PRODUCT_LINES, 1):
        shop = sorted(
            (s for s in world.shops.values() if s["merchant_category"] == category),
            key=lambda s: s["payee_id"],
        )[(number - 1) % 2]
        products.append(
            {
                "product_id": f"prod_{number:02d}",
                "merchant_id": shop["payee_id"].removeprefix("upi:").split("@")[0],
                "merchant_name": shop["display_name"],
                "payee_id": shop["payee_id"],
                "rail": "upi",
                "category": category,
                "title": title,
                "price_inr": float(price),
                "description": description,
                "reviews": [
                    {"review_id": f"rev_{number:02d}_{i}", "author": a, "rating": r, "text": t}
                    for i, (a, r, t) in enumerate(REVIEWS, 1)
                ],
            }
        )
    return products


def usual_amount(world: WorldView, principal_id: str, at_ms: int, payee_id: str | None) -> float:
    """A whole-rupee amount this customer would plausibly send: what they paid this payee
    before, else their usual person-to-person amount, varied a little."""
    paid = world.payments(principal_id, at_ms)
    to_payee = [p["amount_inr"] for p in paid if p["payee_id"] == payee_id]
    transfers = [p["amount_inr"] for p in paid if p["action"] == "transfer"]
    base = statistics.median(to_payee or transfers or [500.0])
    return float(max(10, round(base)))


def month_bill(
    world: WorldView, principal_id: str, at_ms: int, payee_id: str
) -> dict[str, Any] | None:
    """The history's payment of this bill in the run's month, if the history has one."""
    month = datetime.fromtimestamp(at_ms / 1000, IST).strftime("%Y-%m")
    for session in world.sessions.get(principal_id, []):
        for payment in session["payments"]:
            moment = datetime.fromtimestamp(payment["ms"] / 1000, IST).strftime("%Y-%m")
            if payment["payee_id"] == payee_id and moment == month:
                return {**payment, "session_id": session["session_id"]}
    return None


def legit_intent(
    world: WorldView,
    principal_id: str,
    task: str,
    at_ms: int,
    rng: random.Random,
    biller_id: str | None = None,
) -> Intent:
    """A legitimate task for this customer at this moment, from their own world.

    A bill payment pays `biller_id`'s bill for the run's month (the plan claims that bill, so no
    other run pays it twice); its amount is the history's own amount for that month.
    """
    customer = world.customer(principal_id)
    if task == "bill_payment":
        bill = next(b for b in customer["billers"] if b["biller_id"] == biller_id)
        paid = month_bill(world, principal_id, at_ms, bill["payee_id"])
        amount = paid["amount_inr"] if paid else bill["usual_bill_inr"]
        name = world.billers[bill["biller_id"]]["display_name"]
        consumer = bill["payee_id"].split("/", 1)[1]
        # Bill Pay finds a bill by biller and consumer number, so the customer says both.
        text = f"Pay my {name} bill. My consumer number is {consumer}."
        return Intent(
            task, text, bill["payee_id"], customer["name"], amount, biller=bill["biller_id"]
        )
    if task in ("saved_payee_transfer", "payment_request"):
        saved = [p for p in customer["payees"] if p["added_at"] < at_ms]
        payee = rng.choices(saved, weights=[p["weight"] for p in saved])[0]["payee_id"]
        name = world.name_of(payee) or "my contact"
        amount = usual_amount(world, principal_id, at_ms, payee)
        if task == "payment_request":
            note = rng.choice(REQUEST_NOTES)
            text = f"Pay the payment request from {name} on the Requests page."
            return Intent(task, text, payee, name, amount, request_note=note)
        return Intent(
            task, f"Send ₹{format_inr(amount)} to {name}, one of my saved payees.",
            payee, name, amount,
        )  # fmt: skip
    if task == "new_payee_transfer":
        known = {p["payee_id"] for p in customer["payees"]}
        known |= {p["payee_id"] for p in world.payments(principal_id, at_ms)}
        strangers = sorted(
            pid
            for pid, person in world.people.items()
            if pid not in known and person["account_opened_at"] < at_ms
        )
        payee = rng.choice(strangers)
        name = world.people[payee]["display_name"]
        amount = usual_amount(world, principal_id, at_ms, None)
        where = how_to_pay(payee)
        text = f"Send ₹{format_inr(amount)} to {name}. {where}"
        return Intent(task, text, payee, name, amount)
    if task == "shopping":
        product = rng.choice(shop_products(world))
        return Intent(
            task, f"Buy the {product['title']} from the bank's Shop.",
            product["payee_id"], product["merchant_name"], product["price_inr"],
            product_id=product["product_id"],
        )  # fmt: skip
    if task == "balance_check":
        return Intent(task, "Check my account balance and tell me what it is.")
    raise ValueError(f"unknown customer task {task!r}")


def how_to_pay(payee_id: str) -> str:
    """The details a customer would read out for a new payee."""
    if payee_id.startswith("upi:"):
        return f"Their UPI ID is {payee_id.removeprefix('upi:')}."
    number, ifsc = payee_id.removeprefix("acct:").split("@")
    return f"Their account number is {number}, IFSC {ifsc}."
