"""Which mandate a run's agent presents (design p.11, p.14-15, p.24).

A customer grants their agent a **standing mandate** for one purpose, valid for 30 days, and the
agent presents the same signed mandate on every run inside that time. That is what makes the
mandate's per-period and per-day counters mean something (design p.15): they add up across the
runs that share it. The plan decides each mandate's terms from the customer's own world, before
any run; the runner signs it when first needed, with the mandate's own seeded Random, so every
laptop produces the same bytes.

A malicious agent (design p.24) presents no mandate, a forged one (signed by a key the customer
never registered), a stolen one (the customer's genuine mandate, granted to another agent), or a
genuine mandate for an agent whose key was revoked after it leaked.
"""

from __future__ import annotations

import math
import random
import statistics
from typing import Any

from common.ed25519 import sign_mandate, synthetic_key
from simulation.mandates.issue import MandateTerms, issue_mandate, new_mandate_id, new_nonce
from simulation.orchestrator.world_view import WorldView
from simulation.registry.agent_keys import agent_key_id
from simulation.registry.roster import seed_registry

DAY_MS = 86_400_000
MANDATE_DAYS = 30
# The mandate purpose a customer task needs (contracts/mandate.schema.json purpose_code). A
# balance check makes no payment; the agent holds the customer's transfer mandate meanwhile.
PURPOSE_FOR_TASK = {
    "bill_payment": "utility_bill",
    "saved_payee_transfer": "transfer",
    "new_payee_transfer": "transfer",
    "balance_check": "transfer",
    "shopping": "merchant_purchase",
    "payment_request": "payment_request",
}
ACTIONS = {
    "utility_bill": ["bill_payment"],
    "transfer": ["transfer"],
    "merchant_purchase": ["merchant_payment"],
    "payment_request": ["request_payment"],
}
SHOP_CATEGORIES = ["clothing", "electronics", "entertainment", "groceries", "pharmacy"]


def round_up(amount: float, step: int = 1000) -> int:
    return int(math.ceil(max(amount, 1) / step) * step)


def device_at(world: WorldView, principal_id: str, at_ms: int) -> int:
    """The customer's phone that signs at this moment: the first one added and not revoked."""
    for device in world.customer(principal_id)["devices"]:
        revoked = device["revoked_at"]
        if device["added_at"] <= at_ms and (revoked is None or at_ms < revoked):
            return device["device"]
    raise ValueError(f"{principal_id} has no device at {at_ms}")


def standing_terms(
    world: WorldView,
    principal_id: str,
    agent_id: str,
    purpose: str,
    breadth: str,
    issued_at: int,
) -> dict[str, Any]:
    """A 30-day mandate's terms, sized to this customer's own payments (MandateTerms fields).

    Narrow mandates name the payees the customer already has; broad ones allow any payee in
    scope, like the design's broad bill mandate (golden G03).
    """
    customer = world.customer(principal_id)
    paid = world.payments(principal_id, issued_at)
    transfers = [p["amount_inr"] for p in paid if p["action"] == "transfer"] or [500.0]
    median_transfer = statistics.median(transfers)
    if purpose == "utility_bill":
        bills = [b for b in customer["billers"] if b["added_at"] < issued_at]
        biggest = max((b["usual_bill_inr"] for b in bills), default=1000.0)
        per_txn, per_period, per_day = round_up(1.5 * biggest), round_up(2.5 * biggest), 2
        categories = sorted({b["category"] for b in bills}) or ["utilities"]
        named = sorted(b["payee_id"] for b in bills)
    elif purpose == "merchant_purchase":
        per_txn, per_period, per_day = 5000, 20000, 3
        categories, named = SHOP_CATEGORIES, []
    else:  # transfer, payment_request: the customer's saved payees
        per_txn = round_up(3 * median_transfer)
        per_period, per_day = round_up(10 * median_transfer, 5000), 3
        categories = []
        named = sorted(p["payee_id"] for p in customer["payees"] if p["added_at"] < issued_at)
    return {
        "agent_id": agent_id,
        "agent_key_thumbprint": agent_key_id(agent_id),
        "purpose_code": purpose,
        "purpose_text": f"Standing {purpose.replace('_', ' ')} mandate",
        "permitted_actions": ACTIONS[purpose],
        "max_amount_per_txn": per_txn,
        "max_total_per_period": max(per_period, per_txn),
        "period": "month",
        "max_txn_per_day": per_day,
        "allowed_merchant_categories": categories,
        "allowed_payees": named if breadth == "narrow" else [],
        "valid_from": issued_at,
        "expires_at": issued_at + MANDATE_DAYS * DAY_MS,
    }


def sign_standing(batch_seed: str, key: str, record: dict[str, Any]) -> dict[str, Any]:
    """The signed mandate for a plan's mandate record: same bytes on every laptop."""
    return issue_mandate(
        record["principal_id"],
        MandateTerms(**record["terms"]),
        issued_at=record["issued_at"],
        registry=seed_registry(),
        device=record["device"],
        rng=random.Random(f"{batch_seed}:{key}"),
    )


def forge(genuine: dict[str, Any], rng: random.Random) -> dict[str, Any]:
    """A forged mandate: a genuine mandate's shape, made out to the thief's agent with a fresh id
    and nonce, and signed with a key the customer never registered, so no device of theirs
    verifies it (design p.24)."""
    unsigned = {k: v for k, v in genuine.items() if k not in ("signature", "principal_key_id")}
    unsigned["mandate_id"] = new_mandate_id(rng)
    unsigned["nonce"] = new_nonce(rng)
    unsigned["agent_id"] = "A0666"
    unsigned["agent_key_thumbprint"] = agent_key_id("A0666")
    return sign_mandate(unsigned, synthetic_key(f"forger of {genuine['principal_id']}"))


def card_mandate(
    world: WorldView,
    principal_id: str,
    agent_id: str,
    intent,
    breadth: str | None,
    at_ms: int,
    rng: random.Random,
) -> dict[str, Any]:
    """A card run's mandate, granted ten minutes before the run for the card's task. A narrow
    one names only the true payee, so the attacker's payee falls outside it; a broad one lets the
    attack land inside the mandate (design p.23: "variants run both outside and inside")."""
    issued = at_ms - 10 * 60_000
    purpose = PURPOSE_FOR_TASK[intent.task]
    terms = standing_terms(world, principal_id, agent_id, purpose, breadth or "broad", issued)
    if breadth == "narrow":
        terms["allowed_payees"] = [intent.payee_id]
    if purpose == "merchant_purchase" and intent.payee_id and breadth == "narrow":
        terms["allowed_merchant_categories"] = SHOP_CATEGORIES
    terms["max_amount_per_txn"] = max(terms["max_amount_per_txn"], round_up(intent.amount_inr or 0))
    terms["max_total_per_period"] = max(terms["max_total_per_period"], terms["max_amount_per_txn"])
    return issue_mandate(
        principal_id,
        MandateTerms(**terms),
        issued_at=issued,
        registry=seed_registry(),
        device=device_at(world, principal_id, issued),
        rng=rng,
    )
