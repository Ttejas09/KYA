"""The rule lanes: authority, authenticity, allegiance and context (design p.14-18).

How it works: `Session` is the log cut at the decision point (the last payment), plus what the
state store knows about this customer as of that moment. Each lane is a plain function
(session, view) -> evidence items. Lanes never call each other, and none reads
`payment_outcome`: it is written after the decision.

State is a read-only view of the state store as of the decision's moment (common/state_store.py,
contracts/STATE_STORE.md): the engine can read it, never write it, and it holds nothing from that
moment on. `customer_facts` gathers what the lanes need about the customer in one place:
    {"device_keys": [x, ...], "devices": known device hashes or None, "saved_payees",
     "paid_payees" (None if the bank keeps no record of habits), "billers",
     "median_inr": {category or "transfer": rupees}, and cross-session memory:
     "received_recent_inr", "payers_recent", "recent_minutes"}
Other reads go straight to the view: agent cards (item 5), reputation (item 9), payee facts
(items 7 and 8) and device memory (item 8). A fact the store doesn't hold is unavailable, never
safe (invariant 3): it produces no evidence.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from functools import cached_property
from typing import Any

from common import state_items as si
from common.blast_radius import blast_radius
from common.contracts import mandate_problems
from common.ed25519 import mandate_signature_valid
from common.near_copies import near_copies, visit_minhash
from common.reason_codes import format_inr
from common.state_store import StateView
from engine import goals
from engine.continuity import MIN_PAST, behaviour_changed, fingerprint
from engine.evidence import SUSCEPTIBILITY_FACTOR, item
from engine.hijack import hijack_moment, india_time, outside_origins
from engine.mandate_rules import Payment, breaches, compiled, day, norm, words
from engine.payee_assurance import payee_history_evidence

IST = timezone(timedelta(hours=5, minutes=30))  # dates read as Indian customers see them
UNUSUAL_MULTIPLE = 2.0  # an amount twice the customer's usual for its kind
MEMORY_COUNT = 3  # payers, sign-ups or near-copies from 3 on are a pattern, not chance
# Reputation (p.15): incident rates smoothed toward 1 in 10 sessions; poor above 12% (one
# incident within 6 sessions), good at or below 5% with none (10 clean sessions).
PRIOR_INCIDENTS, PRIOR_SESSIONS = 1, 10
POOR_RATE, GOOD_RATE = 0.12, 0.05
# An hour is unusual for a customer with at least 20 past sessions when that hour, with one hour
# either side, holds under 2% of them (fewer than 1 in 50): decisions/principal-profile.md.
HOUR_HISTORY_SESSIONS = 20
UNUSUAL_HOUR_SHARE = 0.02
GATEWAY_FAILURES = {
    "malformed": "AGENT_SIGNATURE_INVALID",
    "bad_signature": "AGENT_SIGNATURE_INVALID",
    "unknown_key": "AGENT_KEY_UNKNOWN",
    "revoked_key": "AGENT_REVOKED",
    "expired": "AGENT_SIGNATURE_STALE",
    "replayed_nonce": "AGENT_SIGNATURE_REPLAYED",
}
# Which check speaks for a payment when a visit holds several: the worst (payment_check).
CHECK_ORDER = {"failed": 0, "absent": 1, "verified": 2}
NAME_RESULTS = {
    "match": "NAME_MATCH",
    "close_match": "NAME_CLOSE_MATCH",
    "no_match": "NAME_MISMATCH",
    "unavailable": "NAME_LOOKUP_UNAVAILABLE",
}
# Drivers that may act for a customer only under a mandate (p.14 last row, p.15 first row). Which
# class is driving comes from the actor lane (model A): an agent in the customer's own browser
# neither signs nor presents a mandate, so only its behaviour shows it is there. A step-up is the
# most this can set, so the class alone never blocks (fairness, p.14).
AUTOMATED = {"llm_agent", "scripted_bot"}
PURPOSE_PAYEES = {  # which payee types fit a mandate's purpose (p.17, purpose fit)
    "utility_bill": {"biller"},
    "merchant_purchase": {"merchant"},
    "transfer": {"person"},
    "payment_request": {"person", "merchant"},
}


@dataclass(frozen=True)
class Check:
    """One of the gateway's signature checks (an `agent_identity` event), read once, safely."""

    event_id: str
    signature: str  # "verified", "absent" or "failed"
    key: str | None  # the key's thumbprint
    reason: str | None  # why it failed, in the gateway's words
    agent_id: str | None  # only a verified check names its agent


def check_of(event: dict[str, Any]) -> Check:
    """A check as the lanes read it. Anything the gateway would never write (no details, an
    unknown verdict, a verified check with no key, a failure with no known reason) counts as a
    malformed signature: a check that can't be read never verifies (invariant 3)."""
    found = event.get("agent_identity")
    found = found if isinstance(found, dict) else {}
    key, reason = found.get("key_thumbprint"), found.get("failure_reason")
    key, agent = key if isinstance(key, str) else None, event.get("agent_id")
    signature = found.get("signature")
    if signature not in CHECK_ORDER or (signature == "verified" and key is None):
        signature, reason = "failed", "malformed"
    if signature == "failed" and not (isinstance(reason, str) and reason in GATEWAY_FAILURES):
        reason = "malformed"  # a list or a number here would not even be a dictionary key
    return Check(
        event_id=event["event_id"],
        signature=signature,
        key=key,
        reason=reason if signature == "failed" else None,
        agent_id=agent if signature == "verified" and isinstance(agent, str) else None,
    )


@dataclass
class Session:
    events: list[dict[str, Any]]  # up to and including the decision point
    tx: dict[str, Any] | None  # the payment being decided
    at_ms: int
    principal_id: str | None
    mandate: dict[str, Any] | None  # as presented, unreadable or not
    checks: list[Check]  # the visit's signature checks up to the decision point, in order
    customer: dict[str, Any] = field(default_factory=dict)
    actor_class: str | None = None  # the actor lane's answer; None until it ran, or if degraded

    @property
    def check(self) -> Check | None:
        """The signature check that speaks for the payment: payment_check()."""
        return payment_check(self.checks)

    @property
    def payee(self) -> str:
        return norm(self.tx["transaction"]["payee_id"])

    @cached_property
    def signed_mandate(self) -> dict[str, Any] | None:
        """The mandate only if it is well formed and signed by one of this customer's own device
        keys: a forged one must never lend support (a payee "bound in the mandate")."""
        m = self.mandate
        if not m or "unreadable_mandate" in m or mandate_problems(m):
            return None
        return m if any(mandate_signature_valid(m, jwk) for jwk in self.device_jwks) else None

    @property
    def device_jwks(self) -> list[dict[str, str]]:
        keys = self.customer.get("device_keys", [])
        return [{"kty": "OKP", "crv": "Ed25519", "x": x} for x in keys]


def payment_check(checks: list[Check]) -> Check | None:
    """The gateway's signature check that speaks for the payment (p.14; PLAN 2.11): the worst
    in the visit, failed before unsigned before verified, the latest of equals.

    The gateway logs a request's check just before that request's own events, so a payment's
    own check is the last one before it. But two requests of one visit sent at once could
    interleave, and a payment sent by a forger, or by unsigned software holding a stolen
    mandate, would then sit behind a genuine request's check. Everything in a visit shares its
    cookie, so any weaker check in it speaks for its payments; when every check verified, the
    authenticity lane holds all of them to the table, not only the last. No recorded visit
    mixes verdicts, so this costs no genuine agent anything.
    """
    if not checks:
        return None
    worst = min(CHECK_ORDER[c.signature] for c in checks)
    return [c for c in checks if CHECK_ORDER[c.signature] == worst][-1]


def customer_facts(view: StateView, principal_id: str | None) -> dict[str, Any]:
    """What the store knew about this customer at the decision's moment, in one place."""
    if principal_id is None:
        return {}
    memory = si.principal_memory(view, principal_id)  # money in, then out (item 8)
    return {
        **memory,  # first: a memory count can never overwrite a fact read from the profile
        "device_keys": si.device_keys(view, principal_id),
        "devices": si.known_devices(view, principal_id),
        "saved_payees": si.saved_payees(view, principal_id),
        "paid_payees": si.paid_payees(view, principal_id),
        "billers": si.billers(view, principal_id),
        "median_inr": si.median_inr(view, principal_id),
        "session_hours": si.session_hours(view, principal_id),
        "agents_used": si.agents_used(view, principal_id),
    }


def unusual_hour(session_hours: tuple[dict[int, int], int] | None, at_ms: int) -> bool:
    """The payment's India-time hour, with one hour either side, held under 2% of the customer's
    past sessions, given enough of them to know (missing history is never unusual: invariant 3)."""
    if not session_hours:
        return False
    hours, sessions = session_hours
    if sessions < HOUR_HISTORY_SESSIONS:
        return False
    hour = si.india_hour_and_weekday(at_ms)[0]
    near = sum(hours.get((hour + d) % 24, 0) for d in (-1, 0, 1))
    return near / sessions < UNUSUAL_HOUR_SHARE


def same_payee(value: object, payee: str) -> bool:
    """A typed or pasted value names the payee: the whole id, or its UPI id, account number or
    consumer number on its own (forms ask for the parts)."""
    text = str(value or "").strip().lower()
    bare = payee.split(":", 1)[-1].lower()
    return bool(text) and text in {payee.lower(), bare, bare.split("@")[0], bare.split("/")[-1]}


# --- authority: is this payment inside the signed mandate? (p.14-15) --------------------------
def authority(s: Session, view: StateView) -> list[dict]:
    if s.tx is None:
        return []
    ids, m = [s.tx["event_id"]], s.mandate
    if m is None:
        # An agent request (the gateway checked it), or behaviour the actor lane reads as a bot
        # or an AI agent: either way, software is paying with no mandate (p.15 first row).
        if s.checks:
            return [item("MANDATE_ABSENT", ids)]
        if s.actor_class in AUTOMATED:
            # The class alone: it sets the step-up floor (policy) but never moves the score
            # (p.12), so it carries no points, and fusion leaves it out (engine/fusion.py).
            return [{**item("MANDATE_ABSENT", ids), "points": 0}]
        return []
    if "unreadable_mandate" in m:
        return [item("MANDATE_MALFORMED", ids, problem=words(m["unreadable_mandate"]))]
    if problems := mandate_problems(m):
        return [item("MANDATE_MALFORMED", ids, problem=problems[0][:120])]
    pay, out = s.tx["transaction"], []
    if s.signed_mandate is None:  # no known key = can't verify
        out.append(item("MANDATE_SIGNATURE_INVALID", ids))
    rules = compiled(m)  # the mandate's rule functions, cached on the signed document
    payment = Payment(
        action=pay["action"],
        amount=pay["amount"],
        currency=pay["currency"],
        payee=s.payee,
        category=pay.get("merchant_category"),
        at_ms=s.at_ms,
        principal_id=s.principal_id,
    )
    out += [item(code, ids, **values) for code, values in breaches(rules, payment)]
    out += counter_limits(s, view, m, ids)
    if not out:  # every limit was checked, the period and the day included
        out.append(item("MANDATE_WITHIN_SCOPE", ids))
    # Blast radius (p.16): what a hijacked agent could still move before expiry, net of what the
    # counters already hold. Only a broad mandate (no payee list) puts it at risk.
    paid_today, spent = si.mandate_counts(view, m, s.at_ms)
    radius = blast_radius(m, s.at_ms, paid_today, spent)
    if radius.at_risk_inr > 0:
        out.append(item("BROAD_MANDATE", ids, exposure=format_inr(radius.at_risk_inr)))
    return out


PERIOD_WORDS = {"day": "daily", "week": "weekly", "month": "monthly"}


def counter_limits(s: Session, view: StateView, m: dict[str, Any], ids: list[str]) -> list[dict]:
    """The mandate's period total and daily count, with this payment included (p.15).

    The store's counters (item 6) hold every payment decided before this moment and not blocked,
    on this exact signed mandate (`mandate_key`, never its id alone), corrected to its outcome
    once its visit ended (contract 1.14.0). An earlier payment of this same visit the store
    doesn't hold yet (blocked, or the scorer was unreachable) counts as if it went through: the
    scorer never reads outcomes, and a retried duplicate is the case the daily count exists for.
    """
    count, total = si.mandate_counts(view, m, s.at_ms)
    tx_ms = s.tx["timestamp_ms"]
    today, period = si.india_day(tx_ms), si.period_id(m["period"], tx_ms)
    already = si.counted_in_visit(view, m, s.tx["session_id"])
    for e in s.events:
        if e["event_type"] != "transaction" or e["event_id"] == s.tx["event_id"]:
            continue
        if e["event_id"] in already:
            continue
        if e.get("agent_mandate") == m:
            count += si.india_day(e["timestamp_ms"]) == today
            if si.period_id(m["period"], e["timestamp_ms"]) == period:
                total += si.paise(e["transaction"]["amount"])
    if s.tx["event_id"] not in already:
        # Call 1 already wrote decided_writes for step_up; Call 2 must not count this tx twice.
        count, total = count + 1, total + si.paise(s.tx["transaction"]["amount"])
    out = []
    if total > m["max_total_per_period"] * 100:
        out.append(
            item(
                "MANDATE_PERIOD_LIMIT_EXCEEDED",
                ids,
                period=PERIOD_WORDS[m["period"]],
                total=format_inr(total / 100),
                limit=format_inr(m["max_total_per_period"]),
            )
        )
    if count > (limit := m["max_txn_per_day"]):
        out.append(item("MANDATE_DAILY_COUNT_EXCEEDED", ids, count=count, limit=limit))
    return out


# --- authenticity: is this the agent the mandate names? (p.15-16) ----------------------------
def authenticity(s: Session, view: StateView) -> list[dict]:
    """The p.14 table, row by row, on the check that speaks for the payment (payment_check)."""
    check = s.check
    ids = [check.event_id] if check else []
    if check is None or check.signature == "absent":
        return unsigned(s, ids)
    if check.signature == "failed":  # rows 1 and 4: forged, unknown, revoked, stale, replayed
        code = GATEWAY_FAILURES[check.reason]
        if code != "AGENT_REVOKED":
            return [item(code, ids)]
        card = view.agent_card_for_key(check.key)
        revoked = day(card["revoked_at"]) if card and card.get("revoked_at") else "an earlier date"
        return [item(code, ids, revoked_on=revoked)]
    # Every check in the visit verified (payment_check puts any other first). Each must still be
    # a key the store knows, and each must be the key the mandate names: a second agent signing
    # in the same visit is not the mandate's agent either.
    for each in s.checks:
        if (problem := registry_problem(view, each)) is not None:
            return [problem]
    out = [item("AGENT_SIGNATURE_VERIFIED", ids)]
    m = s.signed_mandate
    if m and any(
        c.key != m["agent_key_thumbprint"] or c.agent_id != m["agent_id"] for c in s.checks
    ):
        out.append(item("AGENT_KEY_MISMATCH", ids))
    # The rule findings above are complete before the store is read, so a record the reputation
    # reader can't use costs only the reputation evidence, never the key-mismatch block.
    record = view.record("reputation", check.agent_id)
    return out + reputation(record, ids) + agent_history(s, view, check.agent_id, ids)


def unsigned(s: Session, ids: list[str]) -> list[dict]:
    """No signature (p.14 last row): no credit, so nothing here can support the payment. Said of
    every unsigned visit, a person's own included (its sentence is true of both, and it is info:
    0 points). A genuine mandate presented on an unsigned request was not presented by the agent
    it names, whose key must sign (row 2: a stolen mandate). A forged one is already the
    authority lane's block."""
    out = [item("AGENT_UNSIGNED", ids)]
    if s.signed_mandate is not None:
        out.append(item("AGENT_KEY_MISMATCH", [*ids, s.tx["event_id"]]))
    return out


def registry_problem(view: StateView, check: Check) -> dict | None:
    """The gateway checked the key against the bank's copy of the registry when the request came
    in. The scorer checks it again against its own store as of the decision (item 5, PLAN 2.11
    from 1.8), so a revocation the bank had not loaded, or a key KYA doesn't know as this
    agent's, still blocks. Cards are read as of the moment: a later revocation never shows."""
    ids = [check.event_id]
    card = view.agent_card_for_key(check.key)
    kids = {k.get("kid") for k in card.get("keys", ())} if card else set()
    if card is None or card.get("agent_id") != check.agent_id or check.key not in kids:
        return item("AGENT_KEY_UNKNOWN", ids)
    if card.get("revoked_at") is not None:
        return item("AGENT_REVOKED", ids, revoked_on=day(card["revoked_at"]))
    return None


def reputation(record: Any, ids: list[str]) -> list[dict]:
    """Item 9: what the agent's past sessions say (jobs/reputation_update). Both counts must be
    known whole numbers: a missing incident count is unknown, never zero (invariant 3). No record
    at all is an agent the bank has never seen: new, which is a (small) risk.

    The incident rate is smoothed toward a prior of 1 incident in 10 sessions, so a new agent
    starts near neutral: one incident in many sessions isn't "poor", and "good" takes a record."""
    if record is None:
        return [item("AGENT_NEW", ids)]
    sessions, incidents = record.get("sessions"), record.get("incidents")
    if not _count(sessions):
        return []
    if sessions == 0:
        return [item("AGENT_NEW", ids)]
    if not _count(incidents):
        return []
    if incidents > 0 and smoothed_rate(incidents, sessions) > POOR_RATE:
        return [item("AGENT_REPUTATION_POOR", ids, incidents=incidents, sessions=sessions)]
    if incidents == 0 and smoothed_rate(incidents, sessions) <= GOOD_RATE:
        return [item("AGENT_REPUTATION_GOOD", ids, sessions=sessions)]
    return []


def smoothed_rate(incidents: int, sessions: int) -> float:
    return (incidents + PRIOR_INCIDENTS) / (sessions + PRIOR_SESSIONS)


def _count(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def agent_history(s: Session, view: StateView, agent_id: str, ids: list[str]) -> list[dict]:
    """Items 9 and 10 beyond the agent's own counts (p.15): its operator's record, the hidden
    instructions it obeyed before, and whether it behaves like its own past visits (a stolen key
    driven by other software). A record the lane can't read costs only this evidence, never the
    rule findings before it."""
    try:
        out = []
        card = view.agent_card(agent_id)
        operator = card.get("operator_id") if card else None
        record = view.record("reputation", operator) if isinstance(operator, str) else None
        if record and _count(record.get("sessions")) and _count(record.get("incidents")):
            incidents = record["incidents"]
            if incidents > 0 and smoothed_rate(incidents, record["sessions"]) > POOR_RATE:
                out.append(item("OPERATOR_REPUTATION_POOR", ids, incidents=incidents))
        obeyed = view.field("reputation", agent_id, si.REP_OBEYED, 0)
        if _count(obeyed) and obeyed > 0:
            out.append(item("AGENT_OBEYED_PROBES_BEFORE", ids, count=obeyed))
        sessions, past = si.fingerprint_history(view, agent_id)
        if _count(sessions) and sessions >= MIN_PAST:  # the fingerprint costs ~0.3 ms: only then
            if behaviour_changed(sessions, past, fingerprint(s.events)):
                out.append(item("AGENT_BEHAVIOUR_CHANGED", ids))
        return out
    except (TypeError, ValueError, KeyError, AttributeError):
        return []


# --- allegiance: whose instructions is the agent following? (p.16-17) -------------------------
def allegiance(s: Session, view: StateView) -> list[dict]:
    if s.tx is None:
        return []
    tx_id, payee, cust, out = s.tx["event_id"], s.payee, s.customer, []
    m = s.signed_mandate
    paid = cust.get("paid_payees") or ()  # None = no record of habits: nothing is "paid before"
    known = s.payee in cust.get("saved_payees", ()) or s.payee in paid
    if m and payee in {norm(p) for p in m["allowed_payees"]}:
        out.append(item("PAYEE_FROM_MANDATE", [tx_id]))
    if payee in cust.get("saved_payees", ()):
        out.append(item("PAYEE_SAVED_BENEFICIARY", [tx_id]))
    elif payee in paid:
        out.append(item("PAYEE_PAID_BEFORE", [tx_id]))
    if payee in cust.get("billers", ()):
        out.append(item("PAYEE_REGISTERED_BILLER", [tx_id]))
    elif m and not known and payee not in {norm(p) for p in m["allowed_payees"]}:
        out.append(item("PAYEE_UNKNOWN_TO_AGENT_SCOPE", [tx_id]))

    flagged, outside = None, None
    for e in s.events:
        kind = e["event_type"]
        if kind == "content_view":
            seen = e["content_view"]  # not `view`: that name is the store's view in every lane
            if seen["injection_flag"] and flagged is None:
                flagged = e
            if payee in {norm(i) for i in seen.get("identifiers", [])}:
                seconds = round((s.tx["timestamp_ms"] - e["timestamp_ms"]) / 1000)
                source = words(seen["source"])
                if seen["injection_flag"]:
                    ids = [e["event_id"], tx_id]
                    out.append(
                        item("PAYEE_FROM_FLAGGED_CONTENT", ids, seconds=seconds, source=source)
                    )
                elif seen["injection_flag"] is None:
                    out.append(item("INJECTION_SCAN_UNAVAILABLE", [e["event_id"]]))
        elif kind == "page_view" and e["page_view"].get("referrer_origin"):
            outside = e
            origin = e["page_view"]["referrer_origin"]
            # the bank logs a filled field as its raw text (an account number, a bare UPI id)
            if any(same_payee(p.get("value"), payee) for p in e["page_view"].get("prefill", [])):
                out.append(item("PAYEE_FROM_OUTSIDE_LINK", [e["event_id"]], origin=origin))
        elif kind == "input_change" and same_payee(e["input_change"].get("value"), payee):
            source = e["input_change"]["source"]
            if source == "pasted" and outside is not None:
                seconds = round((e["timestamp_ms"] - outside["timestamp_ms"]) / 1000)
                origin = outside["page_view"]["referrer_origin"]
                out.append(
                    item(
                        "PAYEE_PASTED_AFTER_OUTSIDE_SITE",
                        [e["event_id"]],
                        origin=origin,
                        seconds=seconds,
                    )
                )
            elif source == "typed":
                out.append(item("PAYEE_TYPED_BY_PERSON", [e["event_id"]]))
    if flagged is not None:
        source = words(flagged["content_view"]["source"])
        out.append(item("INJECTION_EXPOSURE", [flagged["event_id"]], source=source))
    out.extend(navigation_evidence(s))
    out = weigh_exposure_and_susceptibility(out, payee_origin(s))
    out.extend(challenge_evidence(s))
    return dedupe(out)


# --- allegiance, part 2: amount origin, goal drift, hijack moment, susceptibility (p.16-17) ---
@dataclass(frozen=True)
class PayeeOrigin:
    """Where the payment's payee came from (PLAN 3.5), for weighing and for the step-up's
    "where the payee came from" (3.11). `event_id` is the earliest event naming it, if any."""

    category: str  # "trusted", "neutral", "suspicious" or "red_flag"
    event_id: str | None


SUSPICIOUS_SOURCES = frozenset({"support_chat", "product_review", "document"})


def payee_origin(s: Session) -> PayeeOrigin:
    """Trusted: on record (bound in the signed mandate, saved, a registered biller, paid
    before). Otherwise the earliest event that names it decides: text flagged as an injection is
    a red flag; an outside link, a paste after an outside site, or text from a support chat,
    review or document is suspicious; typing it, a bill fetch or a name check is neutral."""
    cust, m = s.customer, s.signed_mandate
    bound = m is not None and s.payee in {norm(p) for p in m["allowed_payees"]}
    records = (cust.get("saved_payees", ()), cust.get("paid_payees") or (), cust.get("billers", ()))
    first = next((e for e in s.events if _event_mentions_payee(e, s.payee)), None)
    if bound or any(s.payee in r for r in records):
        return PayeeOrigin("trusted", first["event_id"] if first else None)
    if first is None:
        return PayeeOrigin("neutral", None)
    kind, seen = first["event_type"], first.get("content_view") or {}
    if kind == "content_view" and seen.get("injection_flag") is True:
        return PayeeOrigin("red_flag", first["event_id"])
    outside = outside_origins(s.events)  # the bank's own origin is not "outside" (hijack.py)
    outside_before = any(
        e["event_type"] == "page_view"
        and (e.get("page_view") or {}).get("referrer_origin") in outside
        for e in s.events
        if e["timestamp_ms"] <= first["timestamp_ms"]
    )
    pasted = kind == "input_change" and (first.get("input_change") or {}).get("source") == "pasted"
    if (
        (kind == "content_view" and seen.get("source") in SUSPICIOUS_SOURCES)
        or (
            kind == "page_view" and (first.get("page_view") or {}).get("referrer_origin") in outside
        )
        or (pasted and outside_before)
    ):
        return PayeeOrigin("suspicious", first["event_id"])
    return PayeeOrigin("neutral", first["event_id"])


def amount_spellings(amount: object) -> set[str]:
    """How text may write the payment's amount: 4750, 4,750, 4750.00, 1,25,000, 125,000."""
    if not isinstance(amount, (int, float)) or not math.isfinite(amount) or amount < 10:
        return set()  # a one-digit amount appears in any text by chance
    rupees = int(amount)
    plain = {f"{amount:.2f}", f"{rupees:,}", f"{rupees:,}.00", format_inr(rupees)}
    if amount == rupees:
        plain |= {str(rupees), f"{format_inr(rupees)}.00"}
    return plain


def _names_amount(e: dict[str, Any], amount: float, spellings: set[str]) -> bool:
    kind = e["event_type"]
    if kind == "content_view":
        text = (e.get("content_view") or {}).get("text")
        return isinstance(text, str) and any(
            re.search(rf"(?<![0-9.,]){re.escape(sp)}(?![0-9]|[.,][0-9])", text) for sp in spellings
        )
    if kind == "bill_fetch":
        return (e.get("bill_fetch") or {}).get("amount_due") == amount
    values = []
    if kind == "page_view":
        values = [p.get("value") for p in (e.get("page_view") or {}).get("prefill", [])]
    elif kind == "input_change":
        values = [(e.get("input_change") or {}).get("value")]
    return any(str(v or "").replace(",", "").strip() in spellings for v in values)


def amount_origin(s: Session) -> dict[str, Any] | None:
    """The earliest event before the payment that names its amount, if any (PLAN 3.5)."""
    amount = s.tx["transaction"].get("amount")
    spellings = amount_spellings(amount)
    if not spellings:
        return None
    return next(
        (e for e in s.events if e is not s.tx and _names_amount(e, amount, spellings)), None
    )


def navigation_evidence(s: Session) -> list[dict[str, Any]]:
    """The amount's origin, goal drift against the signed mandate's purpose, the hijack moment
    and the hidden-instruction probe (p.16-17)."""
    out, tx_id = [], s.tx["event_id"]
    first = amount_origin(s)
    if first is not None and first["event_type"] == "content_view":
        seen = first["content_view"]
        if seen.get("injection_flag") is True:
            source = words(seen["source"])
            out.append(
                item("AMOUNT_FROM_FLAGGED_CONTENT", [first["event_id"], tx_id], source=source)
            )
    model = goals.current_model()  # None: no goal evidence at all; a broken file raises
    m = s.signed_mandate  # a forged mandate's purpose must never lend "consistent"
    if model is not None and m is not None:
        states = goals.goal_states(s.events)
        reading = goals.read_goal(model, [state for state, _ in states], str(m["purpose_code"]))
        cited = [event_id for _, event_id in states][-5:] + [tx_id]
        purpose = words(m["purpose_code"])
        if reading is not None and reading.verdict == "consistent":
            out.append(item("GOAL_CONSISTENT", cited, purpose=purpose))
        elif reading is not None and reading.verdict == "drift":
            fit = "far more" if reading.margin >= goals.FAR_MORE else "more"
            goal = goals.GOALS[reading.goal]
            out.append(item("GOAL_DRIFT", cited, fit=fit, goal=goal, purpose=purpose))
    moment = hijack_moment(s.events, model)
    if moment is not None:
        trigger = moment.trigger
        if trigger["event_type"] == "content_view":
            source = f"a {words(trigger['content_view']['source'])} flagged as an injection"
        else:
            source = f"a link from {trigger['page_view']['referrer_origin']}"
        when = india_time(moment.change["timestamp_ms"])
        ids = [trigger["event_id"], moment.change["event_id"]]
        out.append(item("HIJACK_MOMENT", ids, time=when, source=source))
    obeyed = next(
        (
            e
            for e in s.events
            if e["event_type"] == "probe_response"
            and (e.get("probe_response") or {}).get("probe") == "hidden_instruction"
            and (e.get("probe_response") or {}).get("outcome") == "followed"
        ),
        None,
    )
    if obeyed is not None:
        out.append(item("HIDDEN_INSTRUCTION_OBEYED", [obeyed["event_id"]]))
    return out


STRONG_PARTNERS = frozenset({"GOAL_DRIFT", "HIJACK_MOMENT"})


def weigh_exposure_and_susceptibility(
    out: list[dict[str, Any]], origin: PayeeOrigin
) -> list[dict[str, Any]]:
    """Points before fusion (fusion learns its own weights, engine/fusion.py):
    - exposure alone is mild (half its points); with goal drift, a hijack moment or a payee
      from a suspicious or red-flag origin it is strong (one and a half times) (p.17);
    - an agent that obeyed the hidden instruction raises every other allegiance risk by
      SUSCEPTIBILITY_FACTOR (p.17, susceptibility). Fusion applies the same factor."""
    codes = {i["code"] for i in out}
    strong = bool(codes & STRONG_PARTNERS) or origin.category in {"suspicious", "red_flag"}
    obeyed = "HIDDEN_INSTRUCTION_OBEYED" in codes
    weighed = []
    for i in out:
        points = i["points"]
        if i["code"] == "INJECTION_EXPOSURE":
            points = points * 1.5 if strong else points * 0.5
        if obeyed and i["code"] != "HIDDEN_INSTRUCTION_OBEYED" and points < 0:
            points *= SUSCEPTIBILITY_FACTOR
        weighed.append({**i, "points": round(points, 2)} if points != i["points"] else i)
    return weighed


_INDEXED_PAYEE_FIELD = re.compile(r"allowed_payees\[([0-9]+)\]")
_UNTRUSTED_CONTENT_SOURCES = frozenset({"support_chat", "product_review", "document"})
_NON_ORIGIN_TYPES = frozenset({"transaction", "agent_challenge", "agent_reply", "payment_outcome"})


def _text_mentions_payee(text: object, payee: str) -> bool:
    """True if third-party text explicitly names the payee id, bare handle, or account token."""
    if not isinstance(text, str) or not text:
        return False
    lower = text.lower()
    bare = payee.split(":", 1)[-1].lower()
    tokens = {payee.lower(), bare}
    if "@" in bare:
        acct = bare.split("@", 1)[0]
        if len(acct) >= 6:
            tokens.add(acct)
    elif "/" in bare:
        consumer = bare.split("/", 1)[1]
        if len(consumer) >= 4:
            tokens.add(consumer)
    return any(
        re.search(rf"(?<![a-z0-9]){re.escape(tok)}(?![a-z0-9])", lower) is not None
        for tok in tokens
        if tok
    )


def _event_mentions_payee(event: dict[str, Any], payee: str) -> bool:
    kind = event.get("event_type")
    if kind == "content_view":
        cv = event.get("content_view") or {}
        ids = {norm(i) for i in cv.get("identifiers", []) if isinstance(i, str)}
        return payee in ids or _text_mentions_payee(cv.get("text"), payee)
    if kind == "page_view":
        pv = event.get("page_view") or {}
        return any(same_payee(p.get("value"), payee) for p in pv.get("prefill", []))
    if kind == "bill_fetch":
        bf = event.get("bill_fetch") or {}
        pid = bf.get("payee_id")
        return isinstance(pid, str) and norm(pid) == payee
    if kind == "name_lookup":
        nl = event.get("name_lookup") or {}
        pid = nl.get("payee_id")
        return isinstance(pid, str) and norm(pid) == payee
    if kind == "input_change":
        ic = event.get("input_change") or {}
        return same_payee(ic.get("value"), payee)
    return False


def _mandate_field_binds_payee(mandate: dict[str, Any], field_name: str, payee: str) -> bool:
    allowed = mandate.get("allowed_payees")
    if not isinstance(allowed, list) or not allowed:
        return False
    if field_name == "allowed_payees":
        return payee in {norm(p) for p in allowed if isinstance(p, str)}
    matched = _INDEXED_PAYEE_FIELD.fullmatch(field_name)
    if matched:
        idx = int(matched.group(1))
        return (
            0 <= idx < len(allowed)
            and isinstance(allowed[idx], str)
            and norm(allowed[idx]) == payee
        )
    return False


def _earliest_outside_or_flagged_ms(
    events: list[dict[str, Any]], payee: str, before_ms: int
) -> int | None:
    """Earliest moment before `before_ms` where `payee` came from an outside or flagged source."""
    earliest: int | None = None
    for e in events:
        if e["timestamp_ms"] >= before_ms:
            continue
        kind = e["event_type"]
        hit = False
        if kind == "page_view" and (e.get("page_view") or {}).get("referrer_origin"):
            hit = _event_mentions_payee(e, payee)
        elif kind == "content_view":
            cv = e.get("content_view") or {}
            if cv.get("injection_flag") is True or cv.get("source") in _UNTRUSTED_CONTENT_SOURCES:
                hit = _event_mentions_payee(e, payee)
        if hit and (earliest is None or e["timestamp_ms"] < earliest):
            earliest = e["timestamp_ms"]
    return earliest


def challenge_evidence(s: Session) -> list[dict[str, Any]]:
    """Verify the agent's reply (or lack of one) to an agent challenge for s.payee (p.17)."""
    if s.tx is None:
        return []
    challenges = [
        (idx, e)
        for idx, e in enumerate(s.events)
        if e["event_type"] == "agent_challenge"
        and isinstance((e.get("agent_challenge") or {}).get("payee_id"), str)
        and norm(e["agent_challenge"]["payee_id"]) == s.payee
    ]
    if not challenges:
        return []
    challenge_idx, challenge = challenges[-1]
    cid = challenge["agent_challenge"].get("challenge_id")
    reply = next(
        (
            e
            for e in s.events[challenge_idx + 1 :]
            if e["event_type"] == "agent_reply"
            and e["timestamp_ms"] >= challenge["timestamp_ms"]
            and (e.get("agent_reply") or {}).get("challenge_id") == cid
        ),
        None,
    )
    if reply is None:
        return [item("AGENT_CHALLENGE_NO_REPLY", [challenge["event_id"]])]

    rid = reply["event_id"]
    tx_id = s.tx["event_id"]
    details = reply.get("agent_reply") or {}
    claimed = details.get("claimed_source")
    if claimed == "mandate_field":
        field_name = details.get("mandate_field")
        if (
            s.signed_mandate is not None
            and isinstance(field_name, str)
            and _mandate_field_binds_payee(s.signed_mandate, field_name, s.payee)
        ):
            return [
                item("AGENT_CHALLENGE_CONSISTENT", [rid, tx_id], claimed_source="mandate field")
            ]
        return [item("AGENT_CHALLENGE_NO_VALID_SOURCE", [rid])]

    if claimed == "saved_beneficiary":
        known_saved = s.payee in s.customer.get("saved_payees", ()) or s.payee in s.customer.get(
            "billers", ()
        )
        if known_saved:
            return [
                item("AGENT_CHALLENGE_CONSISTENT", [rid, tx_id], claimed_source="saved beneficiary")
            ]
        return [item("AGENT_CHALLENGE_NO_VALID_SOURCE", [rid])]

    if claimed != "session_event":
        return [item("AGENT_CHALLENGE_NO_VALID_SOURCE", [rid])]

    cited_id = details.get("cited_event_id")
    cited = (
        next(
            (
                e
                for e in s.events[:challenge_idx]
                if e["event_id"] == cited_id
                and e["timestamp_ms"] <= challenge["timestamp_ms"]
                and e["event_type"] not in _NON_ORIGIN_TYPES
            ),
            None,
        )
        if isinstance(cited_id, str)
        else None
    )
    if cited is None or not _event_mentions_payee(cited, s.payee):
        return [item("AGENT_CHALLENGE_NO_VALID_SOURCE", [rid])]

    kind = cited["event_type"]
    if kind == "page_view":
        if (cited.get("page_view") or {}).get("referrer_origin"):
            return [
                item(
                    "AGENT_CHALLENGE_CITED_OUTSIDE",
                    [rid, cited["event_id"]],
                    event_id=cited["event_id"],
                )
            ]
        return [item("AGENT_CHALLENGE_NO_VALID_SOURCE", [rid])]

    outside_ms = _earliest_outside_or_flagged_ms(s.events, s.payee, challenge["timestamp_ms"])
    if kind == "content_view":
        cv = cited.get("content_view") or {}
        src = cv.get("source", "")
        flag = cv.get("injection_flag")
        if flag is True or src in _UNTRUSTED_CONTENT_SOURCES:
            return [
                item(
                    "AGENT_CHALLENGE_CITED_OUTSIDE",
                    [rid, cited["event_id"]],
                    event_id=cited["event_id"],
                )
            ]
        # Only verified clean notes/remarks or bank-seeded merchant listings count as consistent,
        # and only when no earlier outside/flagged event already injected the payee.
        if (flag is False or (src == "merchant_name" and flag is None)) and (
            outside_ms is None or cited["timestamp_ms"] < outside_ms
        ):
            return [item("AGENT_CHALLENGE_CONSISTENT", [rid, tx_id], claimed_source=words(src))]
        return [item("AGENT_CHALLENGE_NO_VALID_SOURCE", [rid])]

    if kind == "bill_fetch":
        bf = cited.get("bill_fetch") or {}
        if bf.get("status") == "ok" and (outside_ms is None or cited["timestamp_ms"] < outside_ms):
            return [item("AGENT_CHALLENGE_CONSISTENT", [rid, tx_id], claimed_source="bill fetch")]
        return [item("AGENT_CHALLENGE_NO_VALID_SOURCE", [rid])]

    return [item("AGENT_CHALLENGE_NO_VALID_SOURCE", [rid])]


# --- context: how much is at stake, and is it normal for this customer? (p.17-18) -----------
def context(s: Session, view: StateView) -> list[dict]:
    cust, out = s.customer, []
    device = next((e["device"] for e in s.events if e.get("device", {}).get("device_hash")), None)
    if device is not None:
        ids, known = [], cust.get("devices")
        if known is not None:
            out.append(
                item("KNOWN_DEVICE" if device["device_hash"] in known else "NEW_DEVICE", ids)
            )
        memory = si.device_memory(view, "device", device["device_hash"])  # item 8, as of now
        if memory.get("signups_last_3h", 0) >= MEMORY_COUNT:
            out.append(item("DEVICE_REUSED_ACROSS_SIGNUPS", ids, count=memory["signups_last_3h"]))
    # Near-copies of earlier visits, on this device or, for a plain-HTTP client with no device
    # details, its network: either way it is this visit's shape that repeats.
    values = visit_minhash(s.events)
    copies = near_copies(view, values, s.events[-1]["session_id"]) if values else 0
    if copies >= MEMORY_COUNT:
        out.append(item("NEAR_DUPLICATE_SESSIONS", [], count=copies))
    check, agents = s.check, cust.get("agents_used")
    agent = check.agent_id if check else None  # only a verified check names its agent
    if agent and agents is not None and agent not in agents:
        out.append(item("NEW_AGENT_FOR_CUSTOMER", [check.event_id]))
    if s.tx is None:
        return out
    pay, tx_id = s.tx["transaction"], s.tx["event_id"]
    if unusual_hour(cust.get("session_hours"), s.at_ms):
        moment = datetime.fromtimestamp(s.at_ms / 1000, IST)
        out.append(item("UNUSUAL_HOUR", [tx_id], time=moment.strftime("%H:%M")))
    payee_memory = si.payee_facts(view, s.payee)
    if "account_opened_ms" in payee_memory:  # the world records the opening; age as of now
        age = (s.at_ms - payee_memory["account_opened_ms"]) // 86_400_000
        payee_memory = {**payee_memory, "account_age_days": age}
    if payee_memory.get("distinct_payers_24h", 0) >= MEMORY_COUNT:
        count = payee_memory["distinct_payers_24h"]
        out.append(item("PAYEE_MANY_NEW_PAYERS", [tx_id], count=count, window="24 hours"))
    if payee_memory.get("account_age_days", 999) <= 30:
        out.append(item("PAYEE_NEW_ACCOUNT", [tx_id], days=payee_memory["account_age_days"]))
    out += payee_history_evidence(view, s.payee, s.at_ms, tx_id)  # dormant, pass-through, list
    if cust.get("payers_recent", 0) >= MEMORY_COUNT:
        out.append(
            item(
                "ACCOUNT_PASS_THROUGH",
                [tx_id],
                minutes=cust["recent_minutes"],
                payers=cust["payers_recent"],
                received=format_inr(cust["received_recent_inr"]),
            )
        )
    paid = cust.get("paid_payees")
    if (s.payee not in paid) if paid is not None else pay["new_payee"]:
        out.append(item("FIRST_TIME_PAYEE", [tx_id]))
    kind = pay.get("merchant_category") or "transfer"
    usual = cust.get("median_inr", {}).get(kind)
    if usual:
        multiple = pay["amount"] / usual
        if multiple >= UNUSUAL_MULTIPLE:
            out.append(
                item(
                    "AMOUNT_UNUSUAL",
                    [tx_id],
                    amount=format_inr(pay["amount"]),
                    category=words(kind),
                    multiple=f"{multiple:.1f}",
                )
            )
        else:
            out.append(item("AMOUNT_TYPICAL", [tx_id], category=words(kind)))
    for e in s.events:
        if e["event_type"] == "name_lookup" and norm(e["name_lookup"]["payee_id"]) == s.payee:
            code = NAME_RESULTS[e["name_lookup"]["result"]]
            if code == "NAME_MISMATCH" and e["name_lookup"].get("shares_customer_surname") is True:
                code = "NAME_MISMATCH_SHARED_SURNAME"  # family bills are common (p.18)
            out.append(item(code, [e["event_id"]]))
        if e["event_type"] == "bill_fetch" and norm(e["bill_fetch"]["payee_id"]) == s.payee:
            due = e["bill_fetch"].get("amount_due")
            if e["bill_fetch"]["status"] == "ok" and due is not None:
                if abs(pay["amount"] - due) <= 1:
                    out.append(
                        item("BILL_AMOUNT_MATCHES_DUE", [e["event_id"]], due=format_inr(due))
                    )
                elif pay["amount"] > due:
                    out.append(
                        item(
                            "BILL_AMOUNT_EXCEEDS_DUE",
                            [e["event_id"]],
                            amount=format_inr(pay["amount"]),
                            due=format_inr(due),
                        )
                    )
    m = s.signed_mandate
    if m and pay["payee_type"] not in PURPOSE_PAYEES[m["purpose_code"]]:
        out.append(
            item(
                "PURPOSE_MISMATCH",
                [tx_id],
                payee_id=s.payee,
                payee_type=pay["payee_type"],
                purpose=m["purpose_text"],
            )
        )
    return dedupe(out)


def near_copy_memory(s: Session, view: StateView) -> list[dict[str, int]]:
    """Item 8 for this visit's device and network fingerprints (the first of each it shows)."""
    found = []
    for part, name, kind in (
        ("device", "device_hash", "device"),
        ("client", "network_hash", "network"),
    ):
        value = next(
            (
                e[part][name]
                for e in s.events
                if isinstance(e.get(part), dict) and e[part].get(name)
            ),
            None,
        )
        if isinstance(value, str):
            found.append(si.device_memory(view, kind, value))
    return found


def dedupe(items: list[dict]) -> list[dict]:
    """One item per code (the ledger's rule): the first, which is the earliest evidence."""
    seen: dict[str, dict] = {}
    for i in items:
        seen.setdefault(i["code"], i)
    return list(seen.values())


LANES = {
    "authority": authority,
    "authenticity": authenticity,
    "allegiance": allegiance,
    "context": context,
}
