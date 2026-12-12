"""The bank's payee name check, logged as a `name_lookup` event just before the payment (p.18).

How it works: the rail's lookup gives the account holder's name (bank/rails `lookup_payee_name`,
from the bank's directory; the account + IFSC rail has none). It is compared with the name the
customer expected to pay (jobs/name_lookup):
- a bill: the customer's own name (it is their bill; a relative's shares their surname);
- a saved payee: the name the customer saved it under;
- a shop or a payment request: the name the page showed them;
- a payee typed by hand: none. The transfer form puts the looked-up name in place of the typed
  one, so comparing them would always "match"; such a payee is logged unavailable (a known limit
  until the form keeps the typed name).
Only the category is logged, never a name (AGENTS.md invariant 10).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from bank.app.store import BankStore, Customer
from bank.rails import lookup_payee_name
from jobs.name_lookup import name_check

# The surname flag is written only once the event contract has the field; until then an event
# carrying it would be refused by the logger's privacy gate, and the check lost with it.
_SCHEMA = Path(__file__).resolve().parents[2] / "contracts" / "event.extended.schema.json"
SURNAME_FIELD = "shares_customer_surname"
SURNAME_IN_CONTRACT = (
    SURNAME_FIELD in json.loads(_SCHEMA.read_text("utf-8"))["$defs"]["name_lookup"]["properties"]
)


def expected_name(
    store: BankStore, customer: Customer, payee_type: str, payee_id: str, payee_name: str
) -> str | None:
    if payee_type == "biller":
        return customer.display_name
    if payee_type == "person":
        saved = store.payees_by_customer.get(customer.customer_id, [])
        return next((p.display_name for p in saved if p.payee_id == payee_id), None)
    return payee_name or None


def name_lookup_event(
    store: BankStore,
    customer: Customer,
    page: str,
    rail: str,
    payee_type: str,
    payee_id: str,
    payee_name: str,
    at_ms: int,
) -> dict[str, Any]:
    holder = lookup_payee_name(rail, payee_id, store.directory)  # type: ignore[arg-type]
    expected = expected_name(store, customer, payee_type, payee_id, payee_name)
    check = name_check(payee_id, expected, holder, customer.display_name)
    details: dict[str, Any] = {"payee_id": payee_id, "result": check.result}
    if SURNAME_IN_CONTRACT and check.result == "no_match":
        details[SURNAME_FIELD] = check.shares_surname
    return {
        "event_type": "name_lookup",
        "timestamp_ms": at_ms,
        "page": page,
        "principal_id": customer.customer_id,
        "name_lookup": details,
    }
