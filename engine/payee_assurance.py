"""Payee assurance beyond the name: the payee's history at our bank and the no-name fallback
(design p.18-19, PLAN 3.13-3.14).

How it works:
- `payee_history_evidence` reads store items 7 and 11 as of the decision (common/state_items.py
  `payee_history`) and reports three mule signs, each only from facts the bank had before then:
  an account at our bank that sat quiet for months and is suddenly paid (dormant-then-active),
  one whose receipts left again within the hour, more than once (pass-through), and a payee on
  the simulated mule watchlist. No history is never a clean history (invariant 3): with nothing
  recorded, nothing is said.
- `no_name_hold` is the end of the no-name fallback (p.18-19). Without a name, the decision falls
  back on the mandate's payee binding, the payee's origin, its history, purpose and amount fit,
  and the agent challenge; each of those that speaks for the payee is support in the ledger. A
  name check that is unavailable weighs nothing, so with no support the probability stays where
  the rest of the ledger puts it, and at a high amount the cost matrix holds (p.20: above
  ₹38,350 even at fusion's lowest p, 1/60). When the decision is that hold and no name and no
  fallback support stood behind it, the bank checks the payee in the background: a ₹1 test
  credit to an account (it returns the holder's name), or a cooling-off delay where a credit
  can't (a bill, a shop). Both are info: they explain the hold, never move it.
"""

from __future__ import annotations

import bisect
from typing import Any

from common import state_items as si
from common.state_store import StateView
from engine.evidence import item

DAY_MS = 86_400_000
DORMANT_DAYS = 90  # a quarter with nothing in or out (builder's choice; the history is 6 months)
PASS_THROUGH_MINUTES = 60  # received money left again within the hour ...
PASS_THROUGH_TIMES = 2  # ... at least twice among its last receipts: a pattern, not chance
RECENT_RECEIPTS = 5
NAMED = {"NAME_MATCH", "NAME_CLOSE_MATCH", "NAME_MISMATCH", "NAME_MISMATCH_SHARED_SURNAME"}
FALLBACK_SUPPORT = {  # p.18 steps 1-5, as the ledger records them
    "PAYEE_FROM_MANDATE",  # 1. the mandate binds the payee
    "PAYEE_SAVED_BENEFICIARY",  # 2. origin: the customer's own records
    "PAYEE_REGISTERED_BILLER",
    "PAYEE_PAID_BEFORE",  # 3. history
    "BILL_AMOUNT_MATCHES_DUE",  # 4. purpose and amount fit
    "AMOUNT_TYPICAL",
    "GOAL_CONSISTENT",
    "AGENT_CHALLENGE_CONSISTENT",  # 5. the agent showed where the payee came from
}
CREDIT_SCHEMES = ("upi:", "acct:")  # a ₹1 credit returns a name only from a person's account


def payee_history_evidence(
    view: StateView, payee: str, at_ms: int, tx_id: str
) -> list[dict[str, Any]]:
    facts, out = si.payee_history(view, payee), []
    # Item 12: written only by the campaign-immunity study (PLAN 4.8), never in headline runs.
    if view.field("hot_list", payee, si.HOT_LISTED) is not None:
        out.append(item("PAYEE_ON_HOT_LIST", [tx_id]))
    if facts["listed_ms"] is not None:
        out.append(item("PAYEE_ON_WATCHLIST", [tx_id]))
    if facts["holder"] is None:  # dormancy and pass-through are seen only at our own bank
        return out
    ins, outs = facts["paid_in_ms"], facts["holder_paid_out_ms"]
    last_active = max(
        [m for m in (facts["opened_ms"], facts["holder_since_ms"], facts["last_paid_ms"]) if m]
        + list(outs[-1:]),
        default=None,
    )
    if last_active is not None and (at_ms - last_active) // DAY_MS >= DORMANT_DAYS:
        out.append(item("PAYEE_DORMANT_THEN_ACTIVE", [tx_id], days=(at_ms - last_active) // DAY_MS))
    fast = []
    for received in ins[-RECENT_RECEIPTS:]:
        n = bisect.bisect_left(outs, received)  # the first money out at or after this receipt
        if n < len(outs) and outs[n] - received <= PASS_THROUGH_MINUTES * 60_000:
            fast.append(outs[n] - received)
    if len(fast) >= PASS_THROUGH_TIMES:
        minutes = max(1, -(-max(fast) // 60_000))  # rounded up: "within N minutes" stays true
        out.append(item("PAYEE_PASS_THROUGH", [tx_id], minutes=minutes))
    return out


def no_name_hold(
    tx: dict[str, Any] | None, payee: str | None, ledger: list[dict[str, Any]], action: str
) -> dict[str, Any] | None:
    """The background check a no-name hold triggers (p.19), or None if this isn't one."""
    if tx is None or action != "hold":
        return None
    codes = {i["code"] for i in ledger}
    if codes & NAMED or codes & FALLBACK_SUPPORT:
        return None
    code = "TEST_CREDIT_SENT" if payee.startswith(CREDIT_SCHEMES) else "COOLING_OFF_APPLIED"
    return item(code, [tx["event_id"]])
