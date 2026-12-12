"""The bank's name check event (bank/app/name_check.py, design p.18): a category, never a name."""

from __future__ import annotations

from dataclasses import replace

from bank.app.name_check import name_lookup_event
from bank.app.store import seed_store
from common.contracts import event_problems
from jobs import name_lookup


def check(store, customer, payee_type, payee_id, payee_name="", rail="upi"):
    event = name_lookup_event(store, customer, "/x", rail, payee_type, payee_id, payee_name, 1)
    assert event_problems({**event, "event_id": "e0001", "session_id": "S-1"}) == []
    assert set(event["name_lookup"]) <= {"payee_id", "result", "shares_customer_surname"}
    return event["name_lookup"]["result"]


def test_each_kind_of_payee_is_checked_against_the_name_the_customer_expected(monkeypatch):
    monkeypatch.setattr(name_lookup, "AVAILABILITY", 1.0)  # every lookup answers, for this test
    store = seed_store()
    aarav = store.customers["C0101"]
    assert check(store, aarav, "person", "upi:meera.sharma@okfake") == "match"  # saved name
    assert check(store, aarav, "biller", "bbps:citypower/900112233", rail="bbps") == "match"
    shop = "upi:chai.corner@okfake"
    assert check(store, aarav, "merchant", shop, "Demo Chai Corner") == "close_match"
    # Someone else's name on the bill: no match (the surname flag waits for the contract).
    priya = replace(aarav, display_name="Priya Nair")
    assert check(store, priya, "biller", "bbps:citypower/900112233", rail="bbps") == "no_match"


def test_a_payee_typed_by_hand_or_on_a_rail_with_no_lookup_is_unavailable():
    store = seed_store()
    aarav = store.customers["C0101"]
    # The form replaced the typed name with the looked-up one: nothing honest to compare.
    assert check(store, aarav, "person", "upi:suresh.k@okfake", "Suresh Kumar") == "unavailable"
    account = "acct:400120009911@KYAB0000202"
    assert check(store, aarav, "person", account, rail="generic") == "unavailable"


def test_a_lookup_that_does_not_answer_is_unavailable(monkeypatch):
    monkeypatch.setattr(name_lookup, "AVAILABILITY", 0.0)
    store = seed_store()
    aarav = store.customers["C0101"]
    assert check(store, aarav, "person", "upi:meera.sharma@okfake") == "unavailable"
