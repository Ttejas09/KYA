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

import base64
import bisect
import hashlib
import math
import statistics
from datetime import datetime, timedelta, timezone
from typing import Any

import datasketches

from common.agent_registry import card_as_of
from common.canonical import mandate_signing_bytes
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

# Item 6, mandate_counters (key: `mandate_key`, never the mandate's id alone; PLAN 2.9)
MANDATE_DAY = "day"  # "day/<YYYY-MM-DD>": add 1 per counted payment that India-time day
MANDATE_TOTAL = "total"  # "total/<period id>": add the payment's amount in paise (whole numbers)
MANDATE_COUNTED = "counted"  # "counted/<session id>": the event ids of its payments now counted

# Item 7, payee_history (key: payee id; PLAN 3.13). Written by jobs/payee_history after each
# session (executed payments only) and by the seed (openings, holders, money mules received).
ACCOUNT_OPENED = "account_opened_ms"  # set, at the opening itself
HOLDER = "holder"  # set: the customer holding this account at our bank (seed); others have none
FIRST_PAID = "first_paid_ms"  # min: first payment the bank saw into this payee
LAST_PAID = "last_paid_ms"  # max: latest payment into it
PAYER_FIRST = "payer_first"  # "payer_first/<principal id>": min, each payer's first payment
PAID_IN = "paid_in_ms"  # append: when money arrived (person accounts only: upi:, acct:)
# Item 7 also keeps, under "principal:<id>", when each customer sent money out (append), so a
# payee held at our bank shows how fast money it received left again (pass-through, p.18-19).
PAID_OUT = "paid_out_ms"

# Item 11, mule_watchlist (key: payee id): simulated entries, each from its listing time (seed)
LISTED = "listed_ms"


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


def session_hours(view: StateView, principal_id: str) -> tuple[dict[int, int], int]:
    """How many of the customer's past sessions started in each India-time hour, and how many
    sessions there were in all (both zero when the bank has no record)."""
    hours = view.submap("profile", principal_id, HOUR)
    return {int(h): n for h, n in hours.items()}, view.field("profile", principal_id, SESSIONS, 0)


def agents_used(view: StateView, principal_id: str) -> frozenset[str] | None:
    """The agents this customer's earlier visits came through; None if the bank keeps no record
    of their habits at all (then no agent can be called new for them)."""
    agents = view.submap("profile", principal_id, AGENT_SESSIONS)
    if not agents and view.field("profile", principal_id, SINCE) is None:
        return None
    return frozenset(agents)


def payee_facts(view: StateView, payee_id: str) -> dict[str, Any]:
    """What the bank knows about a payee: its account opening and the cross-session counts."""
    facts = dict(view.record("payee_history", payee_id) or {})
    facts.update(payee_memory(view, payee_id))
    return facts


HOT_LISTED = "confirmed_ms"  # item 12: when fraud to this payee was confirmed (study only)


def payee_history(view: StateView, payee_id: str) -> dict[str, Any]:
    """Item 7 and 11 for one payee, as of the view (PLAN 3.13): what the bank saw paid into it,
    and, for an account held at our bank, its holder's record start and money sent out. Missing
    facts stay missing (None or empty): no history is never a clean history (invariant 3)."""
    record = view.record("payee_history", payee_id) or {}
    holder = record.get(HOLDER)
    out = (view.record("payee_history", f"principal:{holder}") or {}) if holder else {}
    return {
        "holder": holder,
        "opened_ms": record.get(ACCOUNT_OPENED),
        "first_paid_ms": record.get(FIRST_PAID),
        "last_paid_ms": record.get(LAST_PAID),
        "payers": len(view.submap("payee_history", payee_id, PAYER_FIRST)),
        "paid_in_ms": record.get(PAID_IN, ()),
        "holder_since_ms": view.field("profile", holder, SINCE) if holder else None,
        "holder_paid_out_ms": out.get(PAID_OUT, ()),
        "listed_ms": view.field("mule_watchlist", payee_id, LISTED),
    }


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


# --- item 6: the mandate's own counters -----------------------------------------------------------
# A mandate's id is only a name that anyone can copy into a forgery. If counters were keyed on it,
# a forged mandate's payments could fill the genuine one's limits (or the genuine one's be read
# under the forgery's broader rules). So a counter belongs to one exact signed document: the hash of
# the bytes the customer's key signed, plus the signature itself. A forgery that changes one field
# or one signature character gets counters of its own, which no genuine mandate ever reads.
def mandate_key(mandate: dict[str, Any]) -> str | None:
    """The counters' key for a well-formed mandate (check `mandate_problems` first). None if the
    document can't even be put in signed form (a forged date written as 9e15, say): no key could
    have signed it, so it has no counters, and the authority lane already blocks it."""
    try:
        signed = mandate_signing_bytes(mandate)
    except (ValueError, TypeError):
        return None
    digest = hashlib.sha256(signed)
    digest.update(b"\n" + str(mandate["signature"]).encode("utf-8"))
    return "m:" + digest.hexdigest()


def india_day(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, IST).strftime("%Y-%m-%d")


def period_id(period: str, ms: int) -> str:
    """Which calendar period (contracts/MANDATE.md: India time) a moment falls in: a day, the
    Monday that starts its week, or its month."""
    moment = datetime.fromtimestamp(ms / 1000, IST)
    if period == "day":
        return "day:" + moment.strftime("%Y-%m-%d")
    if period == "week":
        return "week:" + (moment - timedelta(days=moment.weekday())).strftime("%Y-%m-%d")
    if period == "month":
        return "month:" + moment.strftime("%Y-%m")
    raise ValueError(f"unknown mandate period {period!r}")


def paise(amount: float) -> int:
    # Counters add whole numbers only (an exact sum in any order), so money is counted in paise.
    return round(amount * 100)


def mandate_counts(view: StateView, mandate: dict[str, Any], at_ms: int) -> tuple[int, int]:
    """(payments already counted on this mandate's day, paise already counted in its period),
    as of the view: every payment decided before this moment and not blocked, corrected to its
    outcome once its visit had ended (contract 1.14.0)."""
    key = mandate_key(mandate)
    if key is None:
        return 0, 0
    today = view.field("mandate_counters", key, f"{MANDATE_DAY}/{india_day(at_ms)}", 0)
    period = period_id(mandate["period"], at_ms)
    total = view.field("mandate_counters", key, f"{MANDATE_TOTAL}/{period}", 0)
    return today, total


def counted_in_visit(view: StateView, mandate: dict[str, Any], session_id: str) -> frozenset:
    """The event ids of this visit's payments the view already counts on this mandate."""
    key = mandate_key(mandate)
    if key is None:
        return frozenset()
    return view.field("mandate_counters", key, f"{MANDATE_COUNTED}/{session_id}", frozenset())


def mandate_counter_writes(
    mandate: dict[str, Any],
    amount: float,
    paid_ms: int,
    at_ms: int,
    session_id: str,
    tx_event_id: str,
    sign: int = 1,
) -> list[Write]:
    """One payment counted (sign 1) or taken back off (sign -1): one more or one fewer on its
    day, its amount on or off its period, and its event id in or out of its visit's record.
    The day and period are the payment's own; the writes take effect at `at_ms`."""
    key = mandate_key(mandate)
    if key is None:
        return []
    day_field = f"{MANDATE_DAY}/{india_day(paid_ms)}"
    total_field = f"{MANDATE_TOTAL}/{period_id(mandate['period'], paid_ms)}"
    visit_field = f"{MANDATE_COUNTED}/{session_id}"
    return [
        Write(at_ms, "mandate_counters", key, day_field, "add", sign, session_id),
        Write(at_ms, "mandate_counters", key, total_field, "add", sign * paise(amount), session_id),
        Write(
            at_ms,
            "mandate_counters",
            key,
            visit_field,
            "include" if sign > 0 else "exclude",
            tx_event_id,
            session_id,
        ),
    ]


# --- item 8: cross-session memory (PLAN 3.15, design p.19) ----------------------------------------
# Keys: "payee:<payee id>", "consumer:<consumer number>", "device:<hash>", "network:<hash>",
# "principal:<customer id>"; and the near-copy index, "visit:<id>" and "band:<n>:<hash>"
# (common/near_copies.py). The memory updater (jobs/memory_update) writes after each visit, at its
# end. A count over "the last 24 hours" can't be one stored number: written at 10:00, it would
# still read the same at 10:00 the next day. So the writes go into **hour buckets** (UTC hours since
# the epoch), and a read adds up the buckets of the hours before its own moment. The window is
# whole hours: "the last 24 hours" covers the current hour plus the 24 before it.
HOUR_MS = 3_600_000
PAYERS_HLL = "payers_hll"  # "payers_hll/<hour>": set, HyperLogLog of the payers that hour (base64)
PAYMENT_COUNT = "payments_cm"  # "payments_cm/<hour>": set, count-min estimate of payments that hour
SIGNUP_MS = "signup_ms"  # append: the moment of each sign-up made from this device or network
CREDIT_PAISE = "credit_paise"  # "credit_paise/<hour>": add, money received that hour (paise)
CREDIT_PAYERS = "credit_payers"  # "credit_payers/<hour>": include, who sent it
FIRST_CREDIT = "first_credit"  # "first_credit/<hour>": min, the first credit's moment that hour
HLL_LG_K = 10  # 1,024 registers: about 3% error, exact while a bucket holds few payers
PAYEE_WINDOW_H = 24  # PAYEE_MANY_NEW_PAYERS speaks of "the last 24 hours"
SIGNUP_WINDOW_MS = 3 * HOUR_MS  # sign-ups from one device within 3 hours (golden G10)
PASS_THROUGH_WINDOW_H = 24  # money in, then out, within a day


def hour_of(ms: int) -> int:
    return ms // HOUR_MS


def _hours(at_ms: int, span_h: int) -> range:
    now = hour_of(at_ms)
    return range(now - span_h, now + 1)


def hll_text(payers: list[str] | None = None, text: str | None = None) -> str:
    """A HyperLogLog sketch as text a write can hold: `text` (an earlier bucket) plus `payers`."""
    sketch = _hll(text)
    for payer in payers or ():
        sketch.update(payer)
    return base64.b64encode(sketch.serialize_compact()).decode("ascii")


def _hll(text: str | None) -> datasketches.hll_sketch:
    if text is None:
        return datasketches.hll_sketch(HLL_LG_K, datasketches.tgt_hll_type.HLL_4)
    return datasketches.hll_sketch.deserialize(base64.b64decode(text))


def payee_memory(view: StateView, payee_id: str) -> dict[str, int]:
    """Distinct payers in the last hour and the last 24 hours (HyperLogLog buckets unioned, so a
    payer in two hours counts once), and the payments in the last 24 hours (count-min). Empty if
    the memory holds nothing for this payee in the window: unknown, never "no payers"
    (invariant 3). Reads only the window's buckets, never the whole record (fast: p.21)."""
    key, now = f"payee:{payee_id}", hour_of(view.as_of_ms)
    union, last_hour, payments, found = datasketches.hll_union(HLL_LG_K), 0.0, 0, False
    for hour in _hours(view.as_of_ms, PAYEE_WINDOW_H):
        text = view.field("memory", key, f"{PAYERS_HLL}/{hour}")
        if text is not None:
            found, sketch = True, _hll(text)
            union.update(sketch)
            if hour == now:
                last_hour = sketch.get_estimate()
        payments += view.field("memory", key, f"{PAYMENT_COUNT}/{hour}", 0)
    if not found:
        return {}
    return {
        "distinct_payers_24h": round(union.get_result().get_estimate()),
        "distinct_payers_1h": round(last_hour),
        "payments_24h": payments,
    }


def consumer_payments_24h(view: StateView, consumer_number: str) -> int | None:
    """Bill payments to one consumer number in the last 24 hours, whichever biller (count-min);
    None if the memory holds nothing for it in the window."""
    key = f"consumer:{consumer_number}"
    counts = [
        view.field("memory", key, f"{PAYMENT_COUNT}/{h}")
        for h in _hours(view.as_of_ms, PAYEE_WINDOW_H)
    ]
    found = [n for n in counts if n is not None]
    return sum(found) if found else None


def device_memory(view: StateView, kind: str, fingerprint: str) -> dict[str, int]:
    """For a device (kind "device") or network ("network") hash: the sign-ups made from it in the
    last 3 hours. (Near-identical visits are matched on the visit itself: common/near_copies.py.)"""
    signups = view.field("memory", f"{kind}:{fingerprint}", SIGNUP_MS, ())
    if not signups:
        return {}
    since = bisect.bisect_left(signups, view.as_of_ms - SIGNUP_WINDOW_MS)
    return {"signups_last_3h": len(signups) - since}


def principal_memory(view: StateView, principal_id: str) -> dict[str, Any]:
    """Money that arrived in this customer's own account in the last day: how much, from how many
    payers, and how many minutes ago the first of it came (design p.19, pass-through)."""
    key = f"principal:{principal_id}"
    paise_in, payers, first = 0, set(), None
    for hour in _hours(view.as_of_ms, PASS_THROUGH_WINDOW_H):
        moment = view.field("memory", key, f"{FIRST_CREDIT}/{hour}")
        if moment is None:
            continue
        first = moment if first is None else min(first, moment)
        paise_in += view.field("memory", key, f"{CREDIT_PAISE}/{hour}", 0)
        payers |= view.field("memory", key, f"{CREDIT_PAYERS}/{hour}", frozenset())
    if first is None:
        return {}
    return {
        "received_recent_inr": paise_in / 100,
        "payers_recent": len(payers),
        "recent_minutes": max(1, math.ceil((view.as_of_ms - first) / 60_000)),
    }


# --- items 9 and 10: reputation and behavioural fingerprint (PLAN 3.16, design p.15) -------------
# Item 9, reputation (key: agent id, or the operator's id): counts that only grow, so a replay
# rebuilds them in any order. Written by jobs/reputation_update when a visit ends.
REP_SESSIONS = "sessions"  # add 1 per visit whose requests verified as this agent's
REP_INCIDENTS = "incidents"  # add 1 per such visit where a block-level rule fired
REP_OBEYED = "obeyed_probes"  # add 1 per visit where it obeyed a harmless hidden instruction
REP_CHALLENGES = "challenges"  # add 1 per agent challenge it answered (or failed to)
REP_CHALLENGES_FAILED = "challenges_failed"  # add 1 per answer with no valid source, or none
REP_FIRST_SEEN = "first_seen_ms"  # min: the start of its first visit
# Item 10, fingerprint (key: agent id): "values/<feature>": append each visit's value (sorted).
FP_SESSIONS = "sessions"
FP_VALUES = "values"


def fingerprint_history(view: StateView, agent_id: str) -> tuple[int, dict[str, tuple]]:
    """How many past visits the agent's fingerprint holds, and each feature's past values."""
    sessions = view.field("fingerprint", agent_id, FP_SESSIONS, 0)
    return sessions, view.submap("fingerprint", agent_id, FP_VALUES)
