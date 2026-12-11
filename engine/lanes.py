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

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from functools import cached_property
from typing import Any

from common import state_items as si
from common.contracts import mandate_problems
from common.ed25519 import mandate_signature_valid
from common.identifiers import normalise_payee_id
from common.reason_codes import format_inr
from common.state_store import StateView
from engine.evidence import item

IST = timezone(timedelta(hours=5, minutes=30))  # dates read as Indian customers see them
UNUSUAL_MULTIPLE = 2.0  # an amount twice the customer's usual for its kind
MEMORY_COUNT = 3  # payers, sign-ups or near-copies from 3 on are a pattern, not chance
GATEWAY_FAILURES = {
    "malformed": "AGENT_SIGNATURE_INVALID",
    "bad_signature": "AGENT_SIGNATURE_INVALID",
    "unknown_key": "AGENT_KEY_UNKNOWN",
    "revoked_key": "AGENT_REVOKED",
    "expired": "AGENT_SIGNATURE_STALE",
    "replayed_nonce": "AGENT_SIGNATURE_REPLAYED",
    "absent": "AGENT_UNSIGNED",
}
NAME_RESULTS = {
    "match": "NAME_MATCH",
    "close_match": "NAME_CLOSE_MATCH",
    "no_match": "NAME_MISMATCH",
    "unavailable": "NAME_LOOKUP_UNAVAILABLE",
}
PURPOSE_PAYEES = {  # which payee types fit a mandate's purpose (p.17, purpose fit)
    "utility_bill": {"biller"},
    "merchant_purchase": {"merchant"},
    "transfer": {"person"},
    "payment_request": {"person", "merchant"},
}


@dataclass
class Session:
    events: list[dict[str, Any]]  # up to and including the decision point
    tx: dict[str, Any] | None  # the payment being decided
    at_ms: int
    principal_id: str | None
    mandate: dict[str, Any] | None  # as presented, unreadable or not
    identity: dict[str, Any] | None  # the gateway's last signature check before the payment
    customer: dict[str, Any] = field(default_factory=dict)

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


def customer_facts(view: StateView, principal_id: str | None) -> dict[str, Any]:
    """What the store knew about this customer at the decision's moment, in one place."""
    if principal_id is None:
        return {}
    memory = view.record("memory", f"principal:{principal_id}") or {}
    return {
        **memory,  # first: a memory count can never overwrite a fact read from the profile
        "device_keys": si.device_keys(view, principal_id),
        "devices": si.known_devices(view, principal_id),
        "saved_payees": si.saved_payees(view, principal_id),
        "paid_payees": si.paid_payees(view, principal_id),
        "billers": si.billers(view, principal_id),
        "median_inr": si.median_inr(view, principal_id),
    }


def norm(payee_id: str) -> str:
    try:
        return normalise_payee_id(payee_id)
    except ValueError:
        return payee_id


def day(ms: int) -> str:
    try:
        return datetime.fromtimestamp(ms / 1000, IST).strftime("%d %b %Y")
    except (OverflowError, OSError, ValueError):  # a forged date far outside the calendar
        return "an impossible date"


def same_payee(value: object, payee: str) -> bool:
    """A typed or pasted value names the payee: the whole id, or its UPI id, account number or
    consumer number on its own (forms ask for the parts)."""
    text = str(value or "").strip().lower()
    bare = payee.split(":", 1)[-1].lower()
    return bool(text) and text in {payee.lower(), bare, bare.split("@")[0], bare.split("/")[-1]}


def words(code: object) -> str:
    return str(code).replace("_", " ")  # str(): a forged mandate may put anything here


# --- authority: is this payment inside the signed mandate? (p.14-15) --------------------------
def authority(s: Session, view: StateView) -> list[dict]:
    if s.tx is None:
        return []
    ids, m = [s.tx["event_id"]], s.mandate
    if m is None:
        return [item("MANDATE_ABSENT", ids)] if s.identity else []
    if "unreadable_mandate" in m:
        return [item("MANDATE_MALFORMED", ids, problem=words(m["unreadable_mandate"]))]
    if problems := mandate_problems(m):
        return [item("MANDATE_MALFORMED", ids, problem=problems[0][:120])]
    pay, out = s.tx["transaction"], []
    if s.signed_mandate is None:  # no known key = can't verify
        out.append(item("MANDATE_SIGNATURE_INVALID", ids))
    if m["principal_id"] != s.principal_id:
        out.append(item("MANDATE_PRINCIPAL_MISMATCH", ids))
    if s.at_ms < m["valid_from"]:
        out.append(item("MANDATE_NOT_YET_VALID", ids, valid_from=day(m["valid_from"])))
    if s.at_ms >= m["expires_at"]:
        out.append(item("MANDATE_EXPIRED", ids, expired_on=day(m["expires_at"])))
    if pay["action"] not in m["permitted_actions"]:
        out.append(item("MANDATE_ACTION_NOT_PERMITTED", ids, action=words(pay["action"])))
    if pay["currency"] != m["currency"]:
        out.append(
            item(
                "MANDATE_CURRENCY_MISMATCH",
                ids,
                allowed_currency=m["currency"],
                currency=pay["currency"],
            )
        )
    amount = pay["amount"]
    if amount > m["max_amount_per_txn"]:
        limit = format_inr(m["max_amount_per_txn"])
        out.append(item("MANDATE_AMOUNT_EXCEEDED", ids, amount=format_inr(amount), limit=limit))
    allowed = {norm(p) for p in m["allowed_payees"]}
    if allowed and s.payee not in allowed:
        out.append(item("MANDATE_PAYEE_NOT_ALLOWED", ids, payee_id=s.payee))
    category = pay.get("merchant_category")
    if category is not None and category not in m["allowed_merchant_categories"]:
        out.append(item("MANDATE_CATEGORY_NOT_ALLOWED", ids, category=words(category)))
    threshold = m.get("step_up_above")
    if threshold is not None and amount > threshold:
        out.append(
            item(
                "MANDATE_STEP_UP_THRESHOLD",
                ids,
                amount=format_inr(amount),
                threshold=format_inr(threshold),
            )
        )
    out += counter_limits(s, view, m, ids)
    if not out:  # every limit was checked, the period and the day included
        out.append(item("MANDATE_WITHIN_SCOPE", ids))
    if not allowed:
        exposure = format_inr(m["max_amount_per_txn"])
        out.append(item("BROAD_MANDATE", ids, exposure=exposure))
    return out


PERIOD_WORDS = {"day": "daily", "week": "weekly", "month": "monthly"}


def counter_limits(s: Session, view: StateView, m: dict[str, Any], ids: list[str]) -> list[dict]:
    """The mandate's period total and daily count, with this payment included (p.15).

    The store's counters (item 6) hold the payments of visits that had ended before this one,
    counted on this exact signed mandate (`mandate_key`, never its id alone). Earlier payments of
    this same visit aren't there yet, and the scorer never reads their outcomes, so each counts
    as if it went through: the stricter reading (a retried duplicate is the case the daily count
    exists for).
    """
    count, total = si.mandate_counts(view, m, s.at_ms)
    today, period = si.india_day(s.at_ms), si.period_id(m["period"], s.at_ms)
    for e in s.events[:-1]:
        if e["event_type"] == "transaction" and e.get("agent_mandate") == m:
            count += si.india_day(e["timestamp_ms"]) == today
            if si.period_id(m["period"], e["timestamp_ms"]) == period:
                total += si.paise(e["transaction"]["amount"])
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
    if s.identity is None:
        return [item("AGENT_UNSIGNED", [])]
    check, ids = s.identity["agent_identity"], [s.identity["event_id"]]
    if check["signature"] == "absent":
        return [item("AGENT_UNSIGNED", ids)]
    if check["signature"] != "verified":
        code = GATEWAY_FAILURES.get(check["failure_reason"], "AGENT_SIGNATURE_INVALID")
        if code != "AGENT_REVOKED":
            return [item(code, ids)]
        card = view.agent_card_for_key(check["key_thumbprint"])
        revoked = day(card["revoked_at"]) if card and card.get("revoked_at") else "an earlier date"
        return [item(code, ids, revoked_on=revoked)]
    out = [item("AGENT_SIGNATURE_VERIFIED", ids)]
    m = s.signed_mandate
    agent_id = s.identity.get("agent_id")
    if m and (m["agent_key_thumbprint"] != check["key_thumbprint"] or m["agent_id"] != agent_id):
        out.append(item("AGENT_KEY_MISMATCH", ids))
    # The rule findings above are complete before the store is read, so a record the reputation
    # reader can't use costs only the reputation evidence, never the key-mismatch block.
    return out + reputation(view.record("reputation", agent_id), ids)


def reputation(record: Any, ids: list[str]) -> list[dict]:
    """Item 9: what the agent's past sessions say. Both counts must be known whole numbers:
    a missing incident count is unknown, never zero (invariant 3)."""
    sessions = record.get("sessions") if record else None
    incidents = record.get("incidents") if record else None
    if not isinstance(sessions, int) or isinstance(sessions, bool):
        return []
    if sessions == 0:
        return [item("AGENT_NEW", ids)]
    if not isinstance(incidents, int) or isinstance(incidents, bool):
        return []
    if incidents > 0:
        return [item("AGENT_REPUTATION_POOR", ids, incidents=incidents, sessions=sessions)]
    if sessions >= 10:
        return [item("AGENT_REPUTATION_GOOD", ids, sessions=sessions)]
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
    return dedupe(out)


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
        memory = view.record("memory", f"device:{device['device_hash']}") or {}
        if memory.get("signups_last_3h", 0) >= MEMORY_COUNT:
            out.append(item("DEVICE_REUSED_ACROSS_SIGNUPS", ids, count=memory["signups_last_3h"]))
        if memory.get("near_identical_sessions", 0) >= MEMORY_COUNT:
            count = memory["near_identical_sessions"]
            out.append(item("NEAR_DUPLICATE_SESSIONS", ids, count=count))
    if s.tx is None:
        return out
    pay, tx_id = s.tx["transaction"], s.tx["event_id"]
    payee_memory = si.payee_facts(view, s.payee)
    if "account_opened_ms" in payee_memory:  # the world records the opening; age as of now
        age = (s.at_ms - payee_memory["account_opened_ms"]) // 86_400_000
        payee_memory = {**payee_memory, "account_age_days": age}
    if payee_memory.get("distinct_payers_24h", 0) >= MEMORY_COUNT:
        count = payee_memory["distinct_payers_24h"]
        out.append(item("PAYEE_MANY_NEW_PAYERS", [tx_id], count=count, window="24 hours"))
    if payee_memory.get("account_age_days", 999) <= 30:
        out.append(item("PAYEE_NEW_ACCOUNT", [tx_id], days=payee_memory["account_age_days"]))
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
            out.append(item(NAME_RESULTS[e["name_lookup"]["result"]], [e["event_id"]]))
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
