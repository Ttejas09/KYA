"""What each state-store item means: its field names, and the reads the engine makes from them.

How it works: `common/state_store.py` is a generic store (item -> key -> fields). This file fixes
what the fields *are*, in one place, for both sides:
- the writers in `jobs/` (the world seed, the profile updater) import the field names from here;
- the engine reads through the functions below, never by spelling a field itself.
So a writer and a reader can't drift apart (contracts/STATE_STORE.md lists the same layout).

Missing knowledge stays missing (invariant 3): a read the store can't answer returns None, and
the engine then treats that evidence as unavailable, never as safe.
"""

from __future__ import annotations

import statistics
from datetime import datetime, timedelta, timezone
from typing import Any

from common.agent_registry import card_as_of
from common.state_store import StateView, Write

IST = timezone(timedelta(hours=5, minutes=30))
WEEK_MS = 7 * 86_400_000

# Item 1, principal_keys (key: principal id)
KEYS = "keys"  # include/exclude: the public key's `x`, at its added and revoked times

# Item 2, profile (key: principal id). Mirrors simulation/principals/history.py `profile_of`.
SINCE = "since_ms"  # set: when the bank's record of this customer's habits starts
SESSIONS = "sessions"  # add 1 per session that ended
PAYMENTS = "payments"  # add 1 per payment made (executed or pending)
PAID = "paid"  # "paid/<payee id>": add 1 per payment to that payee
AMOUNTS = "amounts"  # "amounts/<category, or transfer>": append each amount (rupees)
TRANSFERS = "transfers"  # append each person-to-person amount (transfer, request_payment)
HOUR = "hour"  # "hour/<0-23>": add 1 per session started in that India-time hour
WEEKDAY = "weekday"  # "weekday/<0-6>", Monday = 0
DEVICES = "devices"  # include: device numbers of the history (simulation's own numbering)
DEVICE_HASHES = "device_hashes"  # include: hashed device ids the bank logged (observed visits)
AGENT_SESSIONS = "agent_sessions"  # "agent_sessions/<agent id>": add 1
AGENT_FIRST = "agent_first"  # "agent_first/<agent id>": min session start
AGENT_LAST = "agent_last"  # "agent_last/<agent id>": max session start

# Item 3, beneficiaries (key: principal id)
SAVED = "saved"  # include: saved payee ids, at their added time
BILLERS = "billers"  # include: registered biller payee ids

# Item 4, payee_directory (key: payee id, or "bbps:<biller id>" for a biller)
PAYEE_TYPE = "payee_type"
CATEGORY = "category"

# Item 7, payee_history (key: payee id)
ACCOUNT_OPENED = "account_opened_ms"  # set, at the opening itself


# Item 5, agent_registry (key: agent id): field "card", set to the card as known from then on
CARD = "card"


def card_writes(cards: list[dict[str, Any]], source: str) -> list[Write]:
    """Item 5: each card as it read once registered, and again once revoked (if it was), so a
    view before the revocation sees no hint of it. Cards must already be checked
    (`common/agent_registry.read_registry` refuses weak keys, one key on two agents ...)."""
    out = []
    for card in cards:
        aid, registered = card["agent_id"], card["registered_at"]
        active = card_as_of(card, registered + 1)  # the card as it read then: no revocation yet
        out.append(Write(registered, "agent_registry", aid, CARD, "set", active, source))
        if card["revoked_at"] is not None:
            out.append(Write(card["revoked_at"], "agent_registry", aid, CARD, "set", card, source))
    return out


# --- reads the engine makes -------------------------------------------------------------------
def device_keys(view: StateView, principal_id: str) -> list[str]:
    """The `x` of every device key this customer had added and not revoked by now."""
    return sorted(view.field("principal_keys", principal_id, KEYS, frozenset()))


def saved_payees(view: StateView, principal_id: str) -> frozenset[str]:
    return frozenset(view.field("beneficiaries", principal_id, SAVED, frozenset()))


def billers(view: StateView, principal_id: str) -> frozenset[str]:
    return frozenset(view.field("beneficiaries", principal_id, BILLERS, frozenset()))


def paid_payees(view: StateView, principal_id: str) -> frozenset[str] | None:
    """Payees this customer has paid before; None if the bank keeps no record of their habits
    (then the bank's own `new_payee` flag is all there is)."""
    if view.field("profile", principal_id, SINCE) is None:
        return None
    return frozenset(view.submap("profile", principal_id, PAID))


def median_inr(view: StateView, principal_id: str) -> dict[str, float]:
    """The customer's usual amount for each kind of payment (merchant category, or transfer)."""
    amounts = view.submap("profile", principal_id, AMOUNTS)
    return {kind: round(statistics.median(values), 2) for kind, values in amounts.items()}


def known_devices(view: StateView, principal_id: str) -> frozenset[str] | None:
    """Hashed device ids seen on this customer's earlier visits; None if none was observed yet
    (a device can only be called new against a record of known ones)."""
    seen = view.field("profile", principal_id, DEVICE_HASHES)
    return None if seen is None else frozenset(seen)


def payee_facts(view: StateView, payee_id: str) -> dict[str, Any]:
    """What the bank knows about a payee: its account opening and the cross-session counts."""
    facts = dict(view.record("payee_history", payee_id) or {})
    facts.update(view.record("memory", f"payee:{payee_id}") or {})
    return facts


def _spread(amounts: tuple[float, ...]) -> dict[str, float]:
    # The same numbers as simulation/principals/history.py `spread`, so the store's profile and
    # the simulation's reference answer can be compared exactly.
    if len(amounts) == 1:
        only = round(amounts[0], 2)
        return {"count": 1, "median": only, "p25": only, "p75": only}
    q = statistics.quantiles(amounts, n=4)
    return {
        "count": len(amounts),
        "median": round(statistics.median(amounts), 2),
        "p25": round(q[0], 2),
        "p75": round(q[2], 2),
    }


def profile(view: StateView, principal_id: str) -> dict[str, Any] | None:
    """The customer's whole profile as of the view's moment (design p.18), in `profile_of`'s
    shape. None if the bank keeps no record of this customer's habits."""
    since = view.field("profile", principal_id, SINCE)
    if since is None:
        return None
    sessions = view.field("profile", principal_id, SESSIONS, 0)
    paid = view.submap("profile", principal_id, PAID)
    hours = view.submap("profile", principal_id, HOUR)
    weekdays = view.submap("profile", principal_id, WEEKDAY)
    transfers = view.field("profile", principal_id, TRANSFERS, ())
    weeks = max(1.0, (view.as_of_ms - since) / WEEK_MS)
    first = view.submap("profile", principal_id, AGENT_FIRST)
    last = view.submap("profile", principal_id, AGENT_LAST)
    agents = {
        agent: {"sessions": n, "first_ms": first[agent], "last_ms": last[agent]}
        for agent, n in sorted(view.submap("profile", principal_id, AGENT_SESSIONS).items())
    }
    return {
        "principal_id": principal_id,
        "as_of_ms": view.as_of_ms,
        "sessions": sessions,
        "payments": view.field("profile", principal_id, PAYMENTS, 0),
        "usual_payees": sorted(
            ([payee, n] for payee, n in paid.items() if n >= 2), key=lambda x: (-x[1], x[0])
        ),
        "spend_by_category": {
            kind: _spread(values)
            for kind, values in sorted(view.submap("profile", principal_id, AMOUNTS).items())
        },
        "median_transfer_inr": round(statistics.median(transfers), 2) if transfers else None,
        "hours": [round(hours.get(str(h), 0) / sessions, 4) for h in range(24)]
        if sessions
        else None,
        "weekdays": [round(weekdays.get(str(d), 0) / sessions, 4) for d in range(7)]
        if sessions
        else None,
        "sessions_per_week": round(sessions / weeks, 2),
        "known_devices": sorted(view.field("profile", principal_id, DEVICES, ())),
        "agents_used": agents,
    }


def india_hour_and_weekday(ms: int) -> tuple[int, int]:
    moment = datetime.fromtimestamp(ms / 1000, IST)
    return moment.hour, moment.weekday()
