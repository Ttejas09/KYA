"""The mandate counters (store item 6): each payment counted on its mandate when it is decided,
then corrected to its outcome when its visit ends (contracts/STATE_STORE.md, 1.14.0; design
p.15-16, the period and daily limits).

How it works:
1. **Which payments.** A `transaction` carrying a well-formed mandate (`mandate_problems` finds
   nothing) issued to the payment's own customer: the `principal_id` on that `transaction`
   event, which the bank sets, never the last customer signed in during the visit (a sign-up or
   a second login later in the same visit would otherwise make it count for nobody). An
   unreadable or forged mandate is blocked by the authority lane anyway.
2. **When decided** (`decided_writes`, called by the service right after /score, and by replays
   right after each decision): a payment the scorer didn't block may still move money, so it is
   counted at once, at the decision moment: one more on its India-time day, its amount in paise
   on its calendar period, and its event id under `counted/<session id>`. The decision itself
   never sees this (its view excludes its own moment); every later decision does, even if the
   visit is never observed (an agent that never logs out, or drops its visit cookie).
3. **When the visit ends** (`counter_writes`, called by /observe): each payment's outcome is
   compared with what is already counted. Executed or pending and not yet counted (the scorer
   was unreachable): count it. Counted, but the money didn't move (declined, or a step-up never
   confirmed): take it back off. Anything else changes nothing, so observing a visit twice
   counts nothing twice.

Every count lives on that exact signed document (`mandate_key`: the hash of what the customer's
key signed plus the signature, never the mandate's id alone), so a forgery that copies a genuine
mandate's id can neither fill nor read the genuine mandate's counters.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterator
from typing import Any

from common import state_items as si
from common.contracts import mandate_problems
from common.state_store import Write

COUNTED = {"executed", "pending"}  # a spending limit covers money that may still move

# (mandate key, session id) -> the event ids of that visit's payments already counted. The
# service answers from its store (`StateStore.written`); with none given, nothing is counted yet.
Counted = Callable[[str, str], Collection[str]]


def nothing_counted(key: str, session_id: str) -> Collection[str]:
    return frozenset()


def payments_under_mandates(events: list[dict[str, Any]]) -> Iterator[tuple[dict, dict, str]]:
    """Each payment that counts on a mandate: (its transaction event, the mandate, its key)."""
    for e in events:
        if e["event_type"] != "transaction":
            continue
        mandate = e.get("agent_mandate")
        if not isinstance(mandate, dict) or mandate_problems(mandate):
            continue
        if mandate["principal_id"] != e.get("principal_id"):  # someone else's limit: not theirs
            continue
        key = si.mandate_key(mandate)
        if key is not None:
            yield e, mandate, key


def _writes(tx: dict, mandate: dict, at_ms: int, sign: int) -> list[Write]:
    amount = float(tx["transaction"]["amount"])
    return si.mandate_counter_writes(
        mandate, amount, tx["timestamp_ms"], at_ms, tx["session_id"], tx["event_id"], sign
    )


def decided_writes(
    events: list[dict[str, Any]], action: str, at_ms: int, counted: Counted = nothing_counted
) -> list[Write]:
    """The payment just decided (the last `transaction` the scorer read), counted at `at_ms`,
    the decision's moment, or refunded if a second challenge call switched step_up to block."""
    payments = [e for e in events if e["event_type"] == "transaction"]
    for tx, mandate, key in payments_under_mandates(payments[-1:]):
        in_counted = tx["event_id"] in counted(key, tx["session_id"])
        if action == "block":
            return _writes(tx, mandate, at_ms, -1) if in_counted else []
        if not in_counted:
            return _writes(tx, mandate, at_ms, 1)
    return []


def counter_writes(log: list[dict[str, Any]], counted: Counted = nothing_counted) -> list[Write]:
    """A finished visit: each payment's count corrected to its outcome, at the visit's end."""
    events = sorted(log, key=lambda e: e["timestamp_ms"])
    if not events:
        return []
    end = events[-1]["timestamp_ms"]
    outcomes = {
        e["payment_outcome"]["transaction_event_id"]: e["payment_outcome"]["status"]
        for e in events
        if e["event_type"] == "payment_outcome"
    }
    out: list[Write] = []
    for tx, mandate, key in payments_under_mandates(events):
        moved = outcomes.get(tx["event_id"]) in COUNTED
        already = tx["event_id"] in counted(key, tx["session_id"])
        if moved and not already:
            out += _writes(tx, mandate, end, 1)
        elif already and not moved:
            out += _writes(tx, mandate, end, -1)
    return out
