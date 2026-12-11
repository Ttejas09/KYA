"""The rule-based baseline: the simple policy KYA is compared against (design p.27, brief p.6).

The design defines it, before any result exists, as three rules:

1. block   when a payment breaks its mandate's amount limit, bound payees or categories;
2. step_up when the browser reports an automation flag, or a new payee gets more than a
           fixed amount (NEW_PAYEE_STEP_UP_ABOVE_INR);
3. allow   otherwise.

How one session is decided:

- The decision is made at the moment the scorer decides: the session's last payment, or its
  last event when there is no payment (contracts/STATE_STORE.md). Nothing after that moment
  is read. payment_outcome events, which record what the bank did with a payment, are skipped
  even before it, exactly as the scorer never reads them.
- Every payment up to that moment goes through the mandate checks and the new-payee check,
  and the first event showing an automation flag counts once. Each rule that fires becomes a
  RuleHit naming the event that proves it.
- The action is the strictest hit, or allow when nothing fires.

A mandate check the baseline can't carry out counts as broken: if the mandate is unreadable,
its limit isn't a number, or its payee or category list isn't a list, the baseline can't show
the payment is inside it, so it blocks. Otherwise the mandate is read literally: a limit is
used at face value, and a list entry that isn't a payee id simply matches nothing. Whether
the mandate is well formed and genuinely signed is the authority lane's job. An amount that
isn't a finite number counts as over every limit.

What it deliberately leaves to KYA's lanes: signatures, mandate expiry, currency, permitted
actions, period totals, behaviour, payee origin and the customer's history. It reads the same
full log KYA reads. The fields it uses are all base-schema fields, but in the bank's logs the
browser's flag can ride on an extended event (telemetry.js attaches it to the first event of
each page), so a to_base() log can lose it, for KYA's actor lane as much as for this baseline.

Written on 2026-12-10 and frozen when PLAN step 1.11 closed, before any session data existed
(docs/decisions/rule-baseline.md). A test pins this file's bytes: any change needs a new
BASELINE_VERSION and a line in that record.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from common.decision_math import strictest
from common.identifiers import normalise_payee_id

BASELINE_VERSION = "1.0.0"

# A payment to a payee the customer has never paid is stepped up above this many rupees.
# From a first-time-transfer hold reportedly proposed in India in April 2026; the source and
# the reasoning are in docs/decisions/rule-baseline.md. Strictly above: ₹10,000 itself passes.
NEW_PAYEE_STEP_UP_ABOVE_INR = 10_000

# Every rule and the action it demands. The three mandate rules are design p.27's "amount,
# payee or category"; the actions match design p.15's minimum actions for the same checks.
RULE_ACTIONS = {
    "mandate_amount": "block",
    "mandate_payee": "block",
    "mandate_category": "block",
    "automation_flag": "step_up",
    "new_payee_amount": "step_up",
}

Event = dict[str, Any]


@dataclass(frozen=True)
class RuleHit:
    """One rule that fired, and the event that proves it."""

    rule: str  # a key of RULE_ACTIONS
    event_id: str
    action: str


@dataclass(frozen=True)
class BaselineDecision:
    """The baseline's answer for one session."""

    action: str  # allow, step_up or block: the baseline never holds
    hits: tuple[RuleHit, ...]  # every rule that fired, in log order; empty means allow
    decided_at: str  # event_id of the decision point
    version: str = BASELINE_VERSION


def decide_rule_baseline(log: list[Event]) -> BaselineDecision:
    """Decide one session log (a list of events in time order) with the three rules."""
    if not log:
        raise ValueError("a session log needs at least one event")
    decision_index = decision_point(log)
    seen = log[: decision_index + 1]

    # Walk the events the decision may see, collecting every rule that fires.
    hits: list[RuleHit] = []
    flag_counted = False
    for event in seen:
        if event["event_type"] == "payment_outcome":
            continue  # what the bank did with an earlier payment: never read, as by the scorer
        if not flag_counted and _automation_flag_on(event):
            hits.append(_hit("automation_flag", event))
            flag_counted = True  # one flagged event proves it; the rest add nothing
        if event["event_type"] == "transaction":
            hits += mandate_breaches(event)
            new_payee_hit = new_payee_over_threshold(event)
            if new_payee_hit is not None:
                hits.append(new_payee_hit)

    # The strictest rule wins; "allow" is the answer when none fired.
    action = strictest("allow", *(hit.action for hit in hits))
    return BaselineDecision(action, tuple(hits), seen[-1]["event_id"])


def decision_point(log: list[Event]) -> int:
    """Index of the event being decided: the last payment, or the last event if none."""
    for index in range(len(log) - 1, -1, -1):
        if log[index]["event_type"] == "transaction":
            return index
    return len(log) - 1


def mandate_breaches(event: Event) -> list[RuleHit]:
    """The mandate rules a transaction event breaks; empty when it carries no mandate."""
    if "agent_mandate" not in event:
        return []  # no mandate presented: nothing to break (KYA's MANDATE_ABSENT isn't ours)
    mandate = event["agent_mandate"]
    if not isinstance(mandate, dict):
        mandate = {}  # anything but an object has no limits, so every check below fails
    payment = event["transaction"]
    hits = []

    # Amount: above the per-payment limit, or a limit that isn't a number.
    if _over(payment["amount"], mandate.get("max_amount_per_txn")):
        hits.append(_hit("mandate_amount", event))

    # Payee: an empty list is a broad mandate (any payee); a list binds the payees exactly.
    allowed_payees = mandate.get("allowed_payees")
    if not isinstance(allowed_payees, list):
        hits.append(_hit("mandate_payee", event))
    elif allowed_payees:
        bound = {_normalised(payee) for payee in allowed_payees} - {None}
        if _normalised(payment["payee_id"]) not in bound:
            hits.append(_hit("mandate_payee", event))

    # Category: checked only for payments that have one; an empty list allows none.
    category = payment["merchant_category"]
    if category is not None:
        allowed_categories = mandate.get("allowed_merchant_categories")
        if not isinstance(allowed_categories, list) or category not in allowed_categories:
            hits.append(_hit("mandate_category", event))

    return hits


def new_payee_over_threshold(event: Event) -> RuleHit | None:
    """A payment to a never-paid payee above NEW_PAYEE_STEP_UP_ABOVE_INR, if this is one."""
    payment = event["transaction"]
    if payment["new_payee"] is True and _over(payment["amount"], NEW_PAYEE_STEP_UP_ABOVE_INR):
        return _hit("new_payee_amount", event)
    return None


def _automation_flag_on(event: Event) -> bool:
    """True only when the browser said navigator.webdriver is true; null means not reported."""
    client = event.get("client")
    return isinstance(client, dict) and client.get("automation_flag") is True


def _over(amount: Any, limit: Any) -> bool:
    """amount > limit, where anything that isn't a finite number counts as over."""
    if not (_finite_number(amount) and _finite_number(limit)):
        return True
    return amount > limit


def _finite_number(value: Any) -> bool:
    if isinstance(value, bool):
        return False  # bool is a kind of int in Python, but true is not a rupee amount
    if isinstance(value, int):
        # Python ints are exact and never infinite. math.isfinite would turn one into a float
        # first and crash on 10**400, which JSON (and so an agent's mandate) can carry.
        return True
    return isinstance(value, float) and math.isfinite(value)


def _normalised(payee_id: Any) -> str | None:
    """The payee id in its one spelling, or None when it isn't a payee id at all."""
    try:
        return normalise_payee_id(payee_id)
    except ValueError:
        return None


def _hit(rule: str, event: Event) -> RuleHit:
    return RuleHit(rule, event["event_id"], RULE_ACTIONS[rule])
