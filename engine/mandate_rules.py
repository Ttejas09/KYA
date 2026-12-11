"""A signed mandate compiled into rule functions, each with its minimum action (design p.15-16).

How it works:
1. **Compile once.** `compiled(mandate)` turns a well-formed mandate into a `CompiledMandate`: its
   allowed payees normalised, its actions and categories as sets, its limits and dates as plain
   fields. The result is cached under `mandate_key`, the hash of the signed document plus its
   signature (common/state_items.py), never the mandate's id: anyone can copy a genuine id into a
   forgery, and keyed by id, a forgery seen first would leave its own broader rules in the cache
   for the genuine mandate (the 1.7 review).
2. **Run every rule on every payment.** Each rule is a plain function of the compiled mandate and
   the payment: it returns the catalogue template's values if the payment breaks it, else None.
   `RULES` pairs each one with its reason code; the code's `min_action` in the catalogue is the
   rule's floor (block for amount, payee, action, dates ...; step-up for the mandate's own
   threshold). The authority lane (engine/lanes.py) turns each breach into evidence.
3. The period total and daily count need the state store, so they are checked beside these, in
   `engine/lanes.py` `counter_limits`. The signature is checked against the customer's own keys
   (`Session.signed_mandate`), not here: it is a fact about who signed, not a rule of the mandate.

Plain Python, not Cedar (PLAN 2.9, kept by the lead): a dozen comparisons, one dependency fewer.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from common import state_items as si
from common.identifiers import normalise_payee_id
from common.reason_codes import format_inr

IST = timezone(timedelta(hours=5, minutes=30))
CACHE_LIMIT = 4_096  # distinct mandates kept; the cache empties when full (bounded memory)
_CACHE: dict[str, CompiledMandate] = {}


@dataclass(frozen=True)
class CompiledMandate:
    principal_id: Any
    valid_from: Any
    expires_at: Any
    actions: frozenset
    currency: Any
    max_amount_per_txn: Any
    allowed_payees: frozenset  # normalised; empty = a broad mandate (any payee)
    allowed_categories: frozenset
    step_up_above: Any


@dataclass(frozen=True)
class Payment:
    """What the rules look at: the payment, when it was made, and whose visit it was."""

    action: str
    amount: float
    currency: str
    payee: str  # normalised
    category: str | None
    at_ms: int
    principal_id: str | None


def compile_mandate(m: dict[str, Any]) -> CompiledMandate:
    """A well-formed mandate (`mandate_problems` found nothing) as rules can read it."""
    return CompiledMandate(
        principal_id=m["principal_id"],
        valid_from=m["valid_from"],
        expires_at=m["expires_at"],
        actions=frozenset(m["permitted_actions"]),
        currency=m["currency"],
        max_amount_per_txn=m["max_amount_per_txn"],
        allowed_payees=frozenset(norm(p) for p in m["allowed_payees"]),
        allowed_categories=frozenset(m["allowed_merchant_categories"]),
        step_up_above=m.get("step_up_above"),
    )


def compiled(m: dict[str, Any]) -> CompiledMandate:
    """The compiled mandate, from the cache when this exact signed document was seen before."""
    key = si.mandate_key(m)
    if key is None:  # can't be put in signed form: compile, but never cache under a guess
        return compile_mandate(m)
    if key not in _CACHE:
        if len(_CACHE) >= CACHE_LIMIT:
            _CACHE.clear()
        _CACHE[key] = compile_mandate(m)
    return _CACHE[key]


# --- the rules: each returns the template's values when the payment breaks it, else None ------
def principal_rule(c: CompiledMandate, p: Payment) -> dict | None:
    return {} if c.principal_id != p.principal_id else None


def not_yet_valid_rule(c: CompiledMandate, p: Payment) -> dict | None:
    return {"valid_from": day(c.valid_from)} if p.at_ms < c.valid_from else None


def expired_rule(c: CompiledMandate, p: Payment) -> dict | None:
    return {"expired_on": day(c.expires_at)} if p.at_ms >= c.expires_at else None


def action_rule(c: CompiledMandate, p: Payment) -> dict | None:
    return {"action": words(p.action)} if p.action not in c.actions else None


def currency_rule(c: CompiledMandate, p: Payment) -> dict | None:
    if p.currency == c.currency:
        return None
    return {"allowed_currency": c.currency, "currency": p.currency}


def amount_rule(c: CompiledMandate, p: Payment) -> dict | None:
    if p.amount <= c.max_amount_per_txn:
        return None
    return {"amount": format_inr(p.amount), "limit": format_inr(c.max_amount_per_txn)}


def payee_rule(c: CompiledMandate, p: Payment) -> dict | None:
    if not c.allowed_payees or p.payee in c.allowed_payees:
        return None
    return {"payee_id": p.payee}


def category_rule(c: CompiledMandate, p: Payment) -> dict | None:
    if p.category is None or p.category in c.allowed_categories:
        return None
    return {"category": words(p.category)}


def step_up_rule(c: CompiledMandate, p: Payment) -> dict | None:
    if c.step_up_above is None or p.amount <= c.step_up_above:
        return None
    return {"amount": format_inr(p.amount), "threshold": format_inr(c.step_up_above)}


RULES: tuple[tuple[str, Callable[[CompiledMandate, Payment], dict | None]], ...] = (
    ("MANDATE_PRINCIPAL_MISMATCH", principal_rule),
    ("MANDATE_NOT_YET_VALID", not_yet_valid_rule),
    ("MANDATE_EXPIRED", expired_rule),
    ("MANDATE_ACTION_NOT_PERMITTED", action_rule),
    ("MANDATE_CURRENCY_MISMATCH", currency_rule),
    ("MANDATE_AMOUNT_EXCEEDED", amount_rule),
    ("MANDATE_PAYEE_NOT_ALLOWED", payee_rule),
    ("MANDATE_CATEGORY_NOT_ALLOWED", category_rule),
    ("MANDATE_STEP_UP_THRESHOLD", step_up_rule),
)


def breaches(c: CompiledMandate, p: Payment) -> list[tuple[str, dict]]:
    """Every rule this payment breaks, in RULES order, with its template's values."""
    out = []
    for code, rule in RULES:
        found = rule(c, p)
        if found is not None:
            out.append((code, found))
    return out


def norm(payee_id: str) -> str:
    try:
        return normalise_payee_id(payee_id)
    except ValueError:
        return payee_id


def day(ms: Any) -> str:
    try:
        return datetime.fromtimestamp(ms / 1000, IST).strftime("%d %b %Y")
    except (OverflowError, OSError, ValueError, TypeError):  # a forged date outside the calendar
        return "an impossible date"


def words(code: object) -> str:
    return str(code).replace("_", " ")  # str(): a forged mandate may put anything here
