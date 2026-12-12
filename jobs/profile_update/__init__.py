"""The profile updater: one finished session -> the writes that update the customer's profile.

Store item 2 (contracts/STATE_STORE.md; design p.18). How it works:
1. A session is first put in one plain shape, a "visit": who, when it started and ended, on which
   device, through which agent, and the payments it made. `visits_of_bank_log` builds one from a
   bank log for each customer signed in during it, with the payments made as that customer; the
   synthetic world's history lines (data/state/world/history.jsonl) already have the shape.
2. `profile_writes(visit)` turns the visit into counts and amounts, every write stamped with the
   moment the session ended. A session never sees itself: its own updates arrive after it.
3. The view adds them back up into the profile (`common/state_items.profile`), which equals
   `profile_of` in simulation/principals/history.py, the reference answer (tested).

Only payments that moved money count: `payment_outcome` executed. A pending (held or stepped-up)
payment hasn't happened yet, and if it were counted, a payee KYA held once would be "paid
before" the next time; a declined or blocked one isn't part of the customer's habits either.
(The mandate counters count pending too: a spending limit covers money that may still move.
Updaters may read `payment_outcome`; the scorer never does.)
"""

from __future__ import annotations

from typing import Any

from common import state_items as si
from common.identifiers import normalise_payee_id
from common.state_store import Write

COUNTED = {"executed"}
PERSON_TO_PERSON = {"transfer", "request_payment"}


def profile_writes(visit: dict[str, Any]) -> list[Write]:
    pid, end, src = visit["principal_id"], visit["end_ms"], visit["session_id"]

    def write(field: str, op: str, value: Any) -> Write:
        return Write(end, "profile", pid, field, op, value, src)

    # The session itself: one more session, at this hour and weekday, on this device.
    hour, weekday = si.india_hour_and_weekday(visit["start_ms"])
    out = [
        write(si.SESSIONS, "add", 1),
        write(f"{si.HOUR}/{hour}", "add", 1),
        write(f"{si.WEEKDAY}/{weekday}", "add", 1),
    ]
    if visit.get("device") is not None:
        out.append(write(si.DEVICES, "include", visit["device"]))
    if visit.get("device_hash"):
        out.append(write(si.DEVICE_HASHES, "include", visit["device_hash"]))
    if visit.get("agent_id"):
        agent, start = visit["agent_id"], visit["start_ms"]
        out += [
            write(f"{si.AGENT_SESSIONS}/{agent}", "add", 1),
            write(f"{si.AGENT_FIRST}/{agent}", "min", start),
            write(f"{si.AGENT_LAST}/{agent}", "max", start),
        ]
    for p in visit["payments"]:
        out += payment_writes(pid, p, end, src)
    return out


def payment_writes(principal_id: str, p: dict[str, Any], at_ms: int, source: str) -> list[Write]:
    """One payment: who was paid, and how much for its kind (merchant category, or transfer)."""

    def write(field: str, op: str, value: Any) -> Write:
        return Write(at_ms, "profile", principal_id, field, op, value, source)

    out = [
        write(si.PAYMENTS, "add", 1),
        write(f"{si.PAID}/{p['payee_id']}", "add", 1),
        write(f"{si.AMOUNTS}/{p['category'] or 'transfer'}", "append", p["amount_inr"]),
    ]
    if p["action"] in PERSON_TO_PERSON:
        out.append(write(si.TRANSFERS, "append", p["amount_inr"]))
    return out


def visits_of_bank_log(log: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A finished bank visit in the updater's shape, once per customer signed in during it (a
    sign-up or a second login can sign in another), each with only the payments made as that
    customer: the `principal_id` on the `transaction` event itself. Empty if nobody signed in."""
    events = sorted(log, key=lambda e: e["timestamp_ms"])
    customers = list(dict.fromkeys(e["principal_id"] for e in events if e.get("principal_id")))
    if not customers:
        return []
    outcomes = {
        e["payment_outcome"]["transaction_event_id"]: e["payment_outcome"]["status"]
        for e in events
        if e["event_type"] == "payment_outcome"
    }
    device = next((e["device"]["device_hash"] for e in events if _device_hash(e)), None)
    agent = next(  # `agent_id` sits on the event itself, beside a verified check's details
        (
            e.get("agent_id")
            for e in events
            if e["event_type"] == "agent_identity"
            and e["agent_identity"].get("signature") == "verified"
        ),
        None,
    )
    visits = []
    for customer in customers:
        payments = []
        for e in events:
            if e["event_type"] != "transaction" or e.get("principal_id") != customer:
                continue
            if outcomes.get(e["event_id"]) in COUNTED:
                pay = e["transaction"]
                payments.append(
                    {
                        "ms": e["timestamp_ms"],  # when it was made (payee history's timing)
                        "payee_id": _normalised(pay["payee_id"]),
                        "category": pay.get("merchant_category"),
                        "amount_inr": float(pay["amount"]),
                        "action": pay["action"],
                    }
                )
        visits.append(
            {
                "session_id": events[0]["session_id"],
                "principal_id": customer,
                "start_ms": events[0]["timestamp_ms"],
                "end_ms": events[-1]["timestamp_ms"],
                "device": None,  # the history's device numbers; a bank visit has a hashed id
                "device_hash": device,
                "agent_id": agent,
                "payments": payments,
            }
        )
    return visits


def visit_of_bank_log(log: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The visit of the last customer signed in, with only their own payments; None if nobody
    signed in. (The service uses `visits_of_bank_log`, which gives every customer theirs.)"""
    visits = visits_of_bank_log(log)
    return visits[-1] if visits else None


def _device_hash(event: dict[str, Any]) -> bool:
    return bool(isinstance(event.get("device"), dict) and event["device"].get("device_hash"))


def _normalised(payee_id: str) -> str:
    try:
        return normalise_payee_id(payee_id)
    except ValueError:
        return payee_id
