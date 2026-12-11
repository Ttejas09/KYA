"""The mandate counter updater: a finished visit -> one more payment on each mandate it paid under.

Store item 6 (contracts/STATE_STORE.md; design p.15-16, the period and daily limits). How it works:
1. Find the visit's customer (the last `principal_id` its events carry) and each `transaction`
   whose `payment_outcome` says the money moved or may still move: executed or pending. A
   declined or blocked payment spent nothing, so it can't use up a limit.
2. Keep only payments carrying a well-formed mandate (`mandate_problems` finds nothing) issued to
   this same customer. An unreadable or forged one is blocked by the authority lane anyway.
3. For each, two writes on the counters of that exact signed document (`mandate_key`, the hash
   of what the customer's key signed plus the signature; never the mandate's id alone): one more
   payment on its India-time day, and its amount, in paise, on its calendar period. The day and
   period are the payment's own; the writes take effect when the visit ended, like every
   after-session update, so a payment never counts towards its own decision.

A forgery that copies a genuine mandate's id but changes anything else, even one character of
the signature, has a key of its own: its payments can never fill the genuine mandate's counters,
and the genuine mandate's checks never read the forgery's.
"""

from __future__ import annotations

from typing import Any

from common import state_items as si
from common.contracts import mandate_problems
from common.state_store import Write

COUNTED = {"executed", "pending"}  # a spending limit covers money that may still move


def counter_writes(log: list[dict[str, Any]]) -> list[Write]:
    events = sorted(log, key=lambda e: e["timestamp_ms"])
    principal = next((e["principal_id"] for e in reversed(events) if e.get("principal_id")), None)
    if principal is None or not events:
        return []
    end, source = events[-1]["timestamp_ms"], events[0]["session_id"]
    outcomes = {
        e["payment_outcome"]["transaction_event_id"]: e["payment_outcome"]["status"]
        for e in events
        if e["event_type"] == "payment_outcome"
    }
    out: list[Write] = []
    for e in events:
        if e["event_type"] != "transaction" or outcomes.get(e["event_id"]) not in COUNTED:
            continue
        mandate = e.get("agent_mandate")
        if not isinstance(mandate, dict) or mandate_problems(mandate):
            continue
        if mandate["principal_id"] != principal:  # someone else's mandate spent nothing of theirs
            continue
        amount = float(e["transaction"]["amount"])
        out += si.mandate_counter_writes(mandate, amount, e["timestamp_ms"], end, source)
    return out
