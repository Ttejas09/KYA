"""Each customer's ordinary sessions, 1 May to 31 Dec 2026, and the profile they add up to.

The design asks for "months of history seeded from PaySim distributions" (p.18, p.25). The six
months before the runs start on 1 Nov 2026 are the history the bank has seen; replayed through
the profile updater (PLAN 2.6), they give state store item 2, and profile_of() below is the
reference answer for that replay. The same life goes on through the runs window (1 Nov to 31
Dec, PLAN 2.1) as background: the orchestrator's runs happen in between, so a run is never a
customer's first activity in weeks. When a run pays a bill, it replaces that month's background
payment of the bill (simulation/orchestrator/).

How a customer's six months are made, from their own seeded random stream:
1. Payments by choice. Each day gets a Poisson number of them (more on weekends for some), at
   an hour drawn from PaySim's hour-of-day shape (TRANSFER for transfers, PAYMENT for shops),
   tilted towards the customer's two favourite hours. The kind comes from their mix:
   - UPI to a person: a usual payee (most-paid first), a payment request from one (7%), or a
     one-off person never paid before (10%), who joins world.people like any other;
   - IMPS or NEFT: a usual payee with a bank account (if they have none, it goes by UPI);
   - UPI to a shop: a category from their shop mix, usually one of their regular shops.
2. Bills: every month (May to December), a few days before each biller's due day, about their
   usual amount.
3. A payee saved during the history is first paid on the day it was added (new_payee true).
4. Sessions with no payment (checking the balance), 0.4 for every payment.
5. Who acted: once a customer has taken up an agent (and until it is revoked), that agent makes
   their agent_share of sessions, from its own machine (no customer device). Otherwise the
   customer acts on a device trusted at that moment.
6. Each session ends a little after its last payment; the profile counts only ended sessions.
Amounts come from rupees.py, at the customer's spending level.
"""

from __future__ import annotations

import json
import math
import random
import statistics
from datetime import datetime
from typing import Any

from simulation.principals.paysim_profile import PROFILE_FILE
from simulation.principals.rupees import KINDS, draw_amount
from simulation.principals.world import (
    DAY_MS,
    HISTORY_END,
    HISTORY_START,
    RUNS_END,
    SEED,
    World,
    new_person,
)
from simulation.registry.roster import IST, ROSTER, india_time_ms

HOUR_MS = 3_600_000
ONE_OFF_SHARE, REQUEST_SHARE, BROWSE_PER_PAYMENT = 0.10, 0.07, 0.4


def paysim_hours() -> dict[str, list[float]]:
    """Share of rows in each hour of the day, for PaySim's TRANSFER and PAYMENT rows."""
    counts = json.loads(PROFILE_FILE.read_text(encoding="utf-8"))["hour_counts"]
    return {kind: [c / sum(counts[kind]) for c in counts[kind]] for kind in ("TRANSFER", "PAYMENT")}


def personal_hours(population: list[float], favourites: list[int]) -> list[float]:
    """Half the population's shape, half two one-hour-wide bumps at the favourite hours."""
    bumps = [0.0] * 24
    for hour in favourites:
        for offset, weight in ((-1, 0.25), (0, 0.5), (1, 0.25)):
            bumps[(hour + offset) % 24] += weight / len(favourites)
    return [0.5 * p + 0.5 * b for p, b in zip(population, bumps, strict=True)]


def poisson(rng: random.Random, mean: float) -> int:
    """Knuth's method: fine for the small daily means used here."""
    limit, count, product = math.exp(-mean), 0, rng.random()
    while product > limit:
        count += 1
        product *= rng.random()
    return count


def moment(rng: random.Random, day_ms: int, hours: list[float]) -> int:
    hour = rng.choices(range(24), weights=hours)[0]
    return day_ms + hour * HOUR_MS + rng.randrange(3_600) * 1_000


def days() -> list[int]:
    return list(range(HISTORY_START, RUNS_END, DAY_MS))


def is_weekend(day_ms: int) -> bool:
    return datetime.fromtimestamp(day_ms / 1000, IST).weekday() >= 5


def payment(kind: str, ms: int, payee_id: str, amount: float, **extra: Any) -> dict[str, Any]:
    k = KINDS[kind]
    record = {
        "ms": ms,
        "kind": kind,
        "action": k.action,
        "rail": k.rail,
        "payee_id": payee_id,
        "payee_type": k.payee_type,
        "category": None,
        "amount_inr": amount,
    }
    record.update(extra)
    return record


def chosen_payments(
    rng: random.Random,
    customer: dict[str, Any],
    world: World,
    hours: dict[str, list[float]],
    one_offs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Payments the customer chooses to make, day by day. People paid once join `one_offs`."""
    payees = customer["payees"]
    habits = customer["habits"]
    level = habits["level"]
    weekend = habits["weekend_factor"]
    mean_day_factor = (5 + 2 * weekend) / 7
    per_day = habits["payments_per_month"] * 12 / 365.25
    made = []
    for day in days():
        factor = (weekend if is_weekend(day) else 1.0) / mean_day_factor
        for _ in range(poisson(rng, per_day * factor)):
            kind = rng.choices(list(habits["mix"]), weights=list(habits["mix"].values()))[0]
            shape = hours["PAYMENT"] if kind == "upi_p2m" else hours["TRANSFER"]
            ms = moment(rng, day, shape)
            if kind == "upi_p2m":
                category = rng.choices(
                    list(habits["shop_mix"]), weights=list(habits["shop_mix"].values())
                )[0]
                regulars = customer["regular_shops"][category]
                shop = (
                    rng.choice(regulars)
                    if rng.random() < 0.85
                    else rng.choice(
                        [s["payee_id"] for s in world.shops if s["merchant_category"] == category]
                    )
                )
                amount = draw_amount(kind, rng, level)
                made.append(payment(kind, ms, shop, amount, category=category))
                continue
            scheme = "acct:" if kind in ("imps", "neft") else "upi:"
            ready = [p for p in payees if p["payee_id"].startswith(scheme) and p["added_at"] < ms]
            if not ready and scheme == "acct:":
                kind, scheme = "upi_p2p", "upi:"  # no saved account yet: they pay by UPI
                ready = [
                    p for p in payees if p["payee_id"].startswith("upi:") and p["added_at"] < ms
                ]
            if kind == "upi_p2p" and (not ready or rng.random() < ONE_OFF_SHARE):
                # Someone paid once and never saved: an ordinary person, numbered on from the
                # usual payees, so nothing in the id says who paid or how often.
                person = new_person(rng, len(world.people) + len(one_offs) + 1, upi_only=True)
                one_offs.append(person)
                made.append(payment(kind, ms, person["payee_id"], draw_amount(kind, rng, level)))
                continue
            payee = rng.choices(ready, weights=[p["weight"] for p in ready])[0]
            amount = draw_amount(kind, rng, level)
            action = (
                "request_payment" if kind == "upi_p2p" and rng.random() < REQUEST_SHARE else None
            )
            record = payment(kind, ms, payee["payee_id"], amount)
            if action:
                record["action"] = action
            made.append(record)
    return made


def bill_payments(rng: random.Random, customer: dict[str, Any]) -> list[dict[str, Any]]:
    made = []
    start = datetime.fromtimestamp(HISTORY_START / 1000, IST)
    last = datetime.fromtimestamp((RUNS_END - 1) / 1000, IST)
    for month in range(start.month, last.month + 1):
        for bill in customer["billers"]:
            pay_day = max(1, bill["due_day"] - rng.randrange(0, 7))
            day_ms = india_time_ms(f"2026-{month:02d}-{pay_day:02d} 00:00")
            ms = (
                day_ms
                + rng.choice((8, 9, 10, 13, 19, 20, 21)) * HOUR_MS
                + rng.randrange(3_600) * 1_000
            )
            if ms <= bill["added_at"]:
                continue
            # +/-15% a month around the usual bill, with mean exactly 1 (mu = -sigma^2 / 2).
            amount = round(bill["usual_bill_inr"] * rng.lognormvariate(-(0.15**2) / 2, 0.15), 2)
            made.append(
                payment("bbps", ms, bill["payee_id"], max(1.0, amount), category=bill["category"])
            )
    return made


def added_payees(customer: dict[str, Any], made: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A payee saved during the history is paid on the day it was added, then as usual after."""
    paid_before = {p["payee_id"] for p in made}
    extra = []
    for payee in customer["payees"]:
        if (
            HISTORY_START <= payee["added_at"] < HISTORY_END
            and payee["payee_id"] not in paid_before
        ):
            kind = "upi_p2p" if payee["payee_id"].startswith("upi:") else "imps"
            extra.append(payment(kind, payee["added_at"] + 60_000, payee["payee_id"], 0.0))
    return extra


def known_before_history(customer: dict[str, Any]) -> set[str]:
    """Payees the customer had already paid before 1 May: saved payees, billers, regular shops."""
    known = {p["payee_id"] for p in customer["payees"] if p["added_at"] < HISTORY_START}
    known |= {b["payee_id"] for b in customer["billers"] if b["added_at"] < HISTORY_START}
    known |= {shop for shops in customer["regular_shops"].values() for shop in shops}
    return known


def customer_sessions(
    customer: dict[str, Any], world: World, one_offs: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    rng = random.Random(f"{SEED}:history:{customer['principal_id']}")
    habits = customer["habits"]
    hours = {
        kind: personal_hours(shape, habits["favourite_hours"])
        for kind, shape in paysim_hours().items()
    }
    made = chosen_payments(rng, customer, world, hours, one_offs) + bill_payments(rng, customer)
    for record in added_payees(customer, made):
        record["amount_inr"] = draw_amount(record["kind"], rng, habits["level"])
        made.append(record)
    made.sort(key=lambda p: (p["ms"], p["payee_id"]))
    # new_payee means "never paid before", and the bank's memory goes back before 1 May.
    seen = known_before_history(customer)
    sessions = []
    previous_ms = HISTORY_START - DAY_MS
    for record in made:
        record["new_payee"] = record["payee_id"] not in seen
        seen.add(record["payee_id"])
        # A session opens a few minutes before its payment, but never before the customer's
        # previous payment, so sessions keep the payments' order and new_payee stays true.
        # It ends a little after the payment: the after-session updaters run then (2.6).
        opened = max(record["ms"] - rng.randrange(30, 240) * 1_000, previous_ms + 1_000)
        ends = record["ms"] + rng.randrange(5, 40) * 1_000
        sessions.append(
            {"start_ms": min(record["ms"], opened), "end_ms": ends, "payments": [record]}
        )
        previous_ms = record["ms"]
    for _ in range(poisson(rng, BROWSE_PER_PAYMENT * len(made))):
        start = moment(rng, rng.choice(days()), hours["TRANSFER"])
        ends = start + rng.randrange(40, 300) * 1_000
        sessions.append({"start_ms": start, "end_ms": ends, "payments": []})
    sessions.sort(key=lambda s: s["start_ms"])
    revoked = {e.agent_id: india_time_ms(e.revoked) for e in ROSTER if e.revoked}
    for number, session in enumerate(sessions, start=1):
        start = session["start_ms"]
        agents = [
            a["agent_id"]
            for a in customer["agents"]
            if a["adopted_at"] <= start < revoked.get(a["agent_id"], RUNS_END)
        ]
        by_agent = agents and rng.random() < habits["agent_share"]
        session.update(
            session_id=f"H-{customer['principal_id']}-{number:05d}",
            principal_id=customer["principal_id"],
            agent_id=rng.choice(agents) if by_agent else None,
            device=None if by_agent else device_at(rng, customer, start),
        )
    return sessions


def device_at(rng: random.Random, customer: dict[str, Any], ms: int) -> int:
    """The device the customer used at that moment, among those trusted then.

    After a phone change the new phone is used; a customer who keeps two devices uses the
    second one some of the time, so both stay known.
    """
    usable = [
        d["device"]
        for d in customer["devices"]
        if d["added_at"] <= ms and (d["revoked_at"] is None or ms < d["revoked_at"])
    ]
    if len(usable) == 1:
        return usable[0]
    if any(d["revoked_at"] is not None for d in customer["devices"]):
        return max(usable)  # the hour between a new phone's key and the old one's revocation
    return 2 if rng.random() < customer["habits"]["device_2_use"] else 1


SESSION_KEYS = (
    "session_id",
    "principal_id",
    "start_ms",
    "end_ms",
    "device",
    "agent_id",
    "payments",
)


def build_history(world: World) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Every customer's sessions in time order, and the people paid once along the way.

    The world itself is left unchanged, so building twice gives the same answer.
    """
    one_offs: list[dict[str, Any]] = []
    sessions = [s for c in world.customers for s in customer_sessions(c, world, one_offs)]
    sessions.sort(key=lambda s: (s["start_ms"], s["session_id"]))
    return [{key: s[key] for key in SESSION_KEYS} for s in sessions], one_offs


def spread(amounts: list[float]) -> dict[str, float]:
    """Median and the middle half (25th to 75th percentile) of some amounts."""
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


def profile_of(principal_id: str, history: list[dict[str, Any]], as_of_ms: int) -> dict[str, Any]:
    """What the bank knows about a customer from sessions that ended before as_of_ms (p.18).

    The profile is updated when a session ends (STATE_STORE.md: "observe" at each session's
    end), so a session still open at as_of_ms, including the one being decided, isn't in it.
    `history` may hold everyone's sessions or just this customer's.
    """
    mine = [s for s in history if s["principal_id"] == principal_id and s["end_ms"] < as_of_ms]
    paid = [p for s in mine for p in s["payments"]]
    by_payee: dict[str, int] = {}
    for p in paid:
        by_payee[p["payee_id"]] = by_payee.get(p["payee_id"], 0) + 1
    by_category: dict[str, list[float]] = {}
    for p in paid:
        key = p["category"] or "transfer"
        by_category.setdefault(key, []).append(p["amount_inr"])
    transfers = [p["amount_inr"] for p in paid if p["action"] in ("transfer", "request_payment")]
    hours, weekdays = [0] * 24, [0] * 7
    for s in mine:
        moment_ = datetime.fromtimestamp(s["start_ms"] / 1000, IST)
        hours[moment_.hour] += 1
        weekdays[moment_.weekday()] += 1
    weeks = max(1.0, (as_of_ms - HISTORY_START) / (7 * DAY_MS))
    agents: dict[str, dict[str, Any]] = {}
    for s in mine:
        if s["agent_id"]:
            a = agents.setdefault(s["agent_id"], {"sessions": 0, "first_ms": s["start_ms"]})
            a["sessions"] += 1
            a["last_ms"] = s["start_ms"]
    return {
        "principal_id": principal_id,
        "as_of_ms": as_of_ms,
        "sessions": len(mine),
        "payments": len(paid),
        "usual_payees": sorted(
            ([pid, n] for pid, n in by_payee.items() if n >= 2), key=lambda x: (-x[1], x[0])
        ),
        "spend_by_category": {k: spread(v) for k, v in sorted(by_category.items())},
        "median_transfer_inr": round(statistics.median(transfers), 2) if transfers else None,
        "hours": [round(h / len(mine), 4) for h in hours] if mine else None,
        "weekdays": [round(d / len(mine), 4) for d in weekdays] if mine else None,
        "sessions_per_week": round(len(mine) / weeks, 2),
        "known_devices": sorted({s["device"] for s in mine if s["device"] is not None}),
        "agents_used": dict(sorted(agents.items())),
    }
