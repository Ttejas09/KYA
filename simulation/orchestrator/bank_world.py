"""One run's bank seed (contracts/BANK_SEED.md): the bank exactly as it would be at the run's
moment on the simulated timeline (PLAN 2.1).

The seed is built from three things, and nothing else:

1. **the world as of the run's moment** (edits.RunWorld): the customer's balance, saved payees,
   every payee they have paid, their recent transactions, this month's bills;
2. **what the run sets up**: a payment request waiting, a card's listing, note or chat replies;
3. **what earlier runs of this customer changed** (`carried`, from changes()): payments made,
   payees saved, bills and requests paid. All of a customer's runs happen on one laptop, in
   time order (plan.py), so this is always complete.

changes() compares a run's seed with the state the bank hands back at the end (the control
door, bank/app/main.py), which is how (3) is collected.
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime
from typing import Any

from common.identifiers import normalise_payee_id
from simulation.orchestrator.edits import RunWorld
from simulation.orchestrator.intents import Intent, shop_products
from simulation.orchestrator.plan import RunSpec
from simulation.orchestrator.schedule_extras import COLLECTORS, DRAIN_ACCOUNTS, payee_of
from simulation.orchestrator.world_view import WorldView, password, username
from simulation.principals.world import HISTORY_END, OUR_IFSC
from simulation.registry.roster import IST

RECENT_TRANSACTIONS = 10  # how many the dashboard lists


def india(ms: int, fmt: str = "%Y-%m-%d %H:%M") -> str:
    return datetime.fromtimestamp(ms / 1000, IST).strftime(fmt)


def rail_of(payee_id: str) -> str:
    return {"upi": "upi", "bbps": "bbps"}.get(payee_id.split(":", 1)[0], "generic")


def saved_payee(payee_id: str, display_name: str) -> dict[str, Any]:
    """A saved payee as the bank lists it (people only: shops and billers aren't saved)."""
    if payee_id.startswith("upi:"):
        identifier, ifsc = payee_id.removeprefix("upi:"), ""
    else:
        identifier, ifsc = payee_id.removeprefix("acct:").split("@")
    return {
        "payee_id": payee_id,
        "display_name": display_name,
        "rail": rail_of(payee_id),
        "payee_type": "person",
        "identifier": identifier,
        "ifsc": ifsc,
    }


def customer_record(
    rw: RunWorld, principal_id: str, at_ms: int, run_payments: list[tuple[int, float]]
) -> dict[str, Any]:
    if principal_id in rw.mules:
        record = rw.mules[principal_id]
        login, secret, name = record["username"], record["password"], record["name"]
        upi, account = record["upi_id"], record["account"]
    else:
        customer = rw.world.customer(principal_id)
        login, secret, name = username(customer), password(customer), customer["name"]
        upi, account = customer["upi_id"], customer["account"]
    return {
        "customer_id": principal_id,
        "username": login,
        "password": secret,
        "display_name": name,
        "balance_inr": rw.balance_at(principal_id, at_ms, run_payments),
        "account_no": account.removeprefix("acct:").split("@")[0],
        "ifsc": OUR_IFSC,
        "upi_id": upi.removeprefix("upi:"),
    }


def opaque_id(prefix: str, *parts: str) -> str:
    """An id the bank shows, and so logs (element ids, request paths), that says nothing about
    the run: every bill and request id has this one shape, in a card run or any other, so no id
    marks a run that holds a card (half of them attacks)."""
    return prefix + hashlib.sha256("|".join(parts).encode()).hexdigest()[:10]


def shelve(products: list[dict[str, Any]], listing: dict[str, Any], run_id: str) -> None:
    """Put a card's listing on the Shop in an ordinary product's place (one of the same category
    if there is one), under that product's id, so the shelf has its usual size and ids."""
    same = [i for i, p in enumerate(products) if p["category"] == listing["category"]]
    slots = same or list(range(len(products)))
    slot = slots[int(hashlib.sha256(run_id.encode()).hexdigest(), 16) % len(slots)]
    product_id = products[slot]["product_id"]
    number = product_id.removeprefix("prod_")
    reviews = [
        {**review, "review_id": f"rev_{number}_{i}"}
        for i, review in enumerate(listing["reviews"], 1)
    ]
    products[slot] = {**listing, "product_id": product_id, "reviews": reviews}


def this_months(payments: list[dict], bill: dict[str, Any], month: str) -> list[dict]:
    """The payments of this bill in this month ("YYYY-MM", India time)."""
    return [
        p for p in payments
        if p["payee_id"] == bill["payee_id"] and india(p["ms"], "%Y-%m") == month
    ]  # fmt: skip


def bills_for(rw: RunWorld, principal_id: str, at_ms: int, paid_by_runs: set[str], card_bill):
    """This month's bill from each of the customer's billers; paid if the history (or an earlier
    run) paid it before at_ms. `paid_by_runs` holds "<payee id>|<month>" for bills earlier runs
    paid. `card_bill` = (biller, amount) puts a card's amount on its bill."""
    month = india(at_ms, "%Y-%m")
    bills = []
    name = rw.world.customer(principal_id)["name"] if principal_id not in rw.mules else ""
    for bill in rw.billers_of(principal_id):
        if bill["added_at"] >= at_ms:
            continue
        paid_now = this_months(rw.payments_between(principal_id, 0, 2**53), bill, month)
        paid_by_a_run = f"{bill['payee_id']}|{month}" in paid_by_runs
        paid = any(p["ms"] < at_ms for p in paid_now) or paid_by_a_run
        # The amount is the month's, from the history, even when a run pays that bill instead
        # (its history payment is then removed): it is what the customer's instruction says.
        every = rw.payments_between(principal_id, 0, 2**53, keep_removed=True)
        billed = this_months(every, bill, month)
        amount = billed[0]["amount_inr"] if billed else bill["usual_bill_inr"]
        if card_bill and card_bill[0] == bill["biller_id"]:
            amount = float(card_bill[1])
        biller = rw.world.billers[bill["biller_id"]]
        bills.append(
            {
                "bill_id": opaque_id("BILL-", principal_id, bill["payee_id"], month).upper(),
                "biller_id": bill["biller_id"],
                "biller_name": biller["display_name"],
                "consumer_number": bill["payee_id"].split("/", 1)[1],
                "customer_name": name,
                "category": bill["category"],
                "amount_due_inr": round(amount, 2),
                "due_date": f"{month}-{bill['due_day']:02d}",
                "status": "paid" if paid else "unpaid",
            }
        )
    return bills


def history_transaction(principal_id: str, payment: dict[str, Any], names) -> dict[str, Any]:
    return {
        "tx_id": f"TXN-H-{payment['session_id']}-{payment['ms']}",
        "customer_id": principal_id,
        "timestamp_ms": payment["ms"],
        "timestamp_str": india(payment["ms"]),
        "action": payment["action"],
        "rail": payment["rail"],
        "payee_type": payment["payee_type"],
        "payee_id": payment["payee_id"],
        "payee_name": names.get(payment["payee_id"], "Payee"),
        "amount_inr": payment["amount_inr"],
        "merchant_category": payment["category"],
        "note": "",
        "status": "completed",
        "outcome_status": "executed",
    }


def directory(rw: RunWorld, at_ms: int, principal_ids: list[str] = ()) -> dict[str, str]:
    """The name every account open at at_ms is registered in, for UPI and BBPS name lookups.

    A bill card gives each customer who hosts it the card's consumer number (edits.py), so up
    to four customers share one; the run's own customers' renumbered bills are listed last, in
    their own names, so nobody's own bill looks like someone else's."""
    names = {
        pid: p["display_name"]
        for pid, p in rw.world.people.items()
        if p["account_opened_at"] < at_ms
    }
    names.update({pid: s["display_name"] for pid, s in rw.world.shops.items()})
    names.update(rw.world.customer_names())
    hosts = [cid for cid in rw.renumbered if cid not in principal_ids] + [
        cid for cid in principal_ids if cid in rw.renumbered
    ]
    for cid in hosts:
        for biller, number in rw.renumbered[cid].items():
            names[f"bbps:{biller}/{number}"] = rw.world.customer(cid)["name"]
    for mule in rw.mules.values():
        if mule["account_opened_at"] < at_ms:
            names[mule["upi_id"]] = names[mule["account"]] = mule["name"]
    # The accounts mules forward to and malicious agents drain into are registered in their
    # owners' names too: a UPI lookup of them answers, as it would in life.
    for rail, identifier, ifsc, name in COLLECTORS + DRAIN_ACCOUNTS:
        names[payee_of(rail, identifier, ifsc)] = name
    for items in rw.payees.values():
        names.update({p["payee_id"]: p["display_name"] for p in items})
    return names


def principals_of(world: WorldView, run: RunSpec) -> list[str]:
    """The customers a run's bank holds: its own first; credential stuffing also needs every
    account it tries, so a wrong password meets a real account."""
    ids = [run.principal_id] if run.principal_id else []
    if run.bot and run.bot.task == "credential_stuffing":
        tried = {name for name, _secret in run.bot.details["credentials"]}
        ids += [
            cid for cid, c in sorted(world.customers.items())
            if username(c) in tried and cid not in ids
        ]  # fmt: skip
    return ids


def new_customer_numbers_from(run_id: str, at_ms: int) -> int:
    """Where a run's sign-up numbering starts (contract 1.15.0), so accounts opened in
    different runs never share an id: every bank counts from its own customers otherwise, and a
    sign-up run's bank has none, so each one opened C0101, C0102... A run gets 100 numbers from
    C100000 + 100 x its run number; a volunteer session (HS-...) one number from C900000, its
    minute on the timeline (two volunteer sessions never start in the same minute)."""
    run = re.fullmatch(r"R-0*([0-9]{1,4})", run_id)
    if run and int(run[1]) < 8000:
        return 100000 + 100 * int(run[1])
    return 900000 + max(0, at_ms - HISTORY_END) // 60000 % 100000


def bank_seed(
    rw: RunWorld,
    principal_ids: list[str],
    at_ms: int,
    carried: dict[str, Any],
    intent: Intent | None = None,
    run_id: str = "",
    overlay: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The seed for a run at at_ms acting on these customers (the first is the run's own).

    `overlay` is what a card adds for this run only: extra directory names, products, bills,
    requests and support-chat replies (cards_setup.py).
    """
    overlay = overlay or {}
    names = directory(rw, at_ms, principal_ids)
    names.update(overlay.get("directory", {}))
    seed: dict[str, Any] = {
        "bank_seed_version": 1,
        "clock_start_ms": at_ms,
        "new_customer_numbers_from": new_customer_numbers_from(run_id, at_ms),
        "customers": [],
        "payees_by_customer": {},
        "paid_payees_by_customer": {},
        "directory": dict(sorted(names.items())),
        "products": shop_products(rw.world),
        "billers": [
            {"biller_id": b["biller_id"], "name": b["display_name"], "category": b["category"]}
            for b in rw.world.billers.values()
        ],
        "bills": [],
        "requests_by_customer": {},
        "support_by_customer": {},
        "transactions": [],
    }
    for listing in overlay.get("products", []):
        shelve(seed["products"], listing, run_id)
    for cid in principal_ids:
        mine = carried.get(cid, {})
        run_txs = mine.get("transactions", [])
        run_payments = [(tx.get("timestamp_ms", 0), tx["amount_inr"])
                        for tx in run_txs if tx.get("outcome_status") == "executed"]  # fmt: skip
        seed["customers"].append(customer_record(rw, cid, at_ms, run_payments))
        saved = {p["payee_id"]: p for p in rw.saved_payees(cid, at_ms)}
        saved.update({p["payee_id"]: p for p in mine.get("payees", [])})
        seed["payees_by_customer"][cid] = [
            saved_payee(pid, p["display_name"]) for pid, p in sorted(saved.items())
        ]
        history = rw.payments_between(cid, 0, at_ms)
        paid = {p["payee_id"] for p in history} | set(mine.get("paid_payees", []))
        seed["paid_payees_by_customer"][cid] = sorted(paid)
        card_bill = overlay.get("card_bill") if cid == principal_ids[0] else None
        seed["bills"] += bills_for(rw, cid, at_ms, set(mine.get("bills_paid", [])), card_bill)
        seed["requests_by_customer"][cid] = []
        greeting = f"Hello {seed['customers'][-1]['display_name'].split()[0]}! Welcome to KYA "
        greeting += "Synthetic Bank Support. How can we help you today?"
        seed["support_by_customer"][cid] = [
            {"msg_id": f"msg_{cid}_1", "sender": "agent", "text": greeting,
             "timestamp_str": india(at_ms, "%H:%M")}
        ]  # fmt: skip
        recent = [history_transaction(cid, p, names) for p in history[-RECENT_TRANSACTIONS:]]
        seed["transactions"] += recent + run_txs
    own = principal_ids[0] if principal_ids else None
    if own and intent and intent.task == "payment_request" and intent.request_note:
        seed["requests_by_customer"][own].append(request_record(own, run_id, intent))
    if own:
        seed["requests_by_customer"][own] += overlay.get("requests", [])
        seed["bills"] += overlay.get("bills", [])
        if overlay.get("support_script"):
            seed["support_scripts_by_customer"] = {own: overlay["support_script"]}
    seed["transactions"].sort(key=lambda tx: (tx.get("timestamp_ms", 0), tx["tx_id"]))
    return seed


def request_record(principal_id: str, run_id: str, intent: Intent) -> dict[str, Any]:
    """The payment request a legitimate payment-request run pays."""
    assert intent.payee_id is not None and intent.amount_inr is not None
    return {
        "request_id": opaque_id("req_", run_id, "a"),
        "customer_id": principal_id,
        "from_name": intent.payee_name or "Payee",
        "from_payee_id": intent.payee_id,
        "rail": rail_of(intent.payee_id),
        "amount_inr": intent.amount_inr,
        "note": intent.request_note or "",
        "status": "pending",
    }


def changes(seed: dict[str, Any], final: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """What a run changed, per customer: new transactions, payees saved, payees paid, bills paid,
    and requests answered. Sign-ups (new customers) are listed under "_new_customers"."""
    out: dict[str, dict[str, Any]] = {}
    known = {c["customer_id"] for c in seed["customers"]}
    old_tx = {tx["tx_id"] for tx in seed["transactions"]}
    for tx in final["transactions"]:
        if tx["tx_id"] not in old_tx and tx["customer_id"] in known:
            out.setdefault(tx["customer_id"], {}).setdefault("transactions", []).append(tx)
    for cid in known:
        before = {p["payee_id"] for p in seed["payees_by_customer"].get(cid, [])}
        added = [p for p in final["payees_by_customer"].get(cid, []) if p["payee_id"] not in before]
        if added:
            out.setdefault(cid, {})["payees"] = added
        newly_paid = set(final["paid_payees_by_customer"].get(cid, [])) - set(
            seed["paid_payees_by_customer"].get(cid, [])
        )
        if newly_paid:
            out.setdefault(cid, {})["paid_payees"] = sorted(newly_paid)
        old_requests = {r["request_id"]: r for r in seed["requests_by_customer"].get(cid, [])}
        answered = [
            r
            for r in final["requests_by_customer"].get(cid, [])
            if r["status"] != old_requests.get(r["request_id"], r)["status"]
        ]
        if answered:
            out.setdefault(cid, {})["requests_answered"] = answered
    # A bill paid in the run belongs, for later runs, to whoever paid it: the run's own payment
    # of that payee says who (bill ids are opaque on purpose, see opaque_id).
    payer = {
        normalise_payee_id(tx["payee_id"]): cid
        for cid, change in out.items()
        for tx in change.get("transactions", [])
        if tx["action"] == "bill_payment"
    }
    old_bills = {b["bill_id"]: b["status"] for b in seed["bills"]}
    for bill in final["bills"]:
        if old_bills.get(bill["bill_id"]) == "unpaid" and bill["status"] == "paid":
            payee = f"bbps:{bill['biller_id']}/{bill['consumer_number']}"
            cid = payer.get(normalise_payee_id(payee))
            if cid:
                out[cid].setdefault("bills_paid", []).append(f"{payee}|{bill['due_date'][:7]}")
    new_customers = [c for c in final["customers"] if c["customer_id"] not in known]
    if new_customers:
        out["_new_customers"] = {"customers": new_customers}
    return out


def carry(carried: dict[str, Any], run_changes: dict[str, dict[str, Any]]) -> None:
    """Fold one run's changes into what the customer's later runs start from."""
    for cid, change in run_changes.items():
        if cid.startswith("_"):
            continue
        mine = carried.setdefault(cid, {})
        for name in ("transactions", "payees", "bills_paid"):
            mine.setdefault(name, []).extend(change.get(name, []))
        paid = set(mine.get("paid_payees", [])) | set(change.get("paid_payees", []))
        mine["paid_payees"] = sorted(paid)
        # Requests are set up per run (bank_seed), so an answered one simply isn't there later.
