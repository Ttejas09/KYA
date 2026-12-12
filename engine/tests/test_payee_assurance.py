"""Payee assurance in the context lane: payee history at our bank, the mule watchlist, the shared
surname, and the no-name fallback's background check (design p.18-19, PLAN 3.13-3.14)."""

from __future__ import annotations

import json
from pathlib import Path

from common import state_items as si
from common.contracts import decision_problems
from common.state_store import StateStore, Write
from engine import score
from engine.evidence import item
from engine.payee_assurance import DAY_MS, no_name_hold, payee_history_evidence
from engine.tests.golden_store import golden_view

ROOT = Path(__file__).resolve().parents[2]
NOW = 1_795_000_000_000
PAYEE = "upi:mule@okfake"
BACKGROUND = {"TEST_CREDIT_SENT", "COOLING_OFF_APPLIED"}


def view_with(*writes: tuple[int, str, str, str, str, object]):
    store = StateStore()
    store.schedule(
        [
            Write(ms, item_, key, field, op, value, "test")
            for ms, item_, key, field, op, value in writes
        ]
    )
    return store.view(NOW)


def codes(view):
    return {i["code"] for i in payee_history_evidence(view, PAYEE, NOW, "e9")}


def test_no_history_says_nothing():
    assert codes(view_with()) == set()  # missing history is never clean, nor a risk


def test_an_account_quiet_for_months_then_paid_is_dormant_then_active():
    opened = NOW - 400 * DAY_MS
    base = [(opened, "payee_history", PAYEE, si.HOLDER, "set", "C1001"),
            (opened, "payee_history", PAYEE, si.ACCOUNT_OPENED, "set", opened)]  # fmt: skip
    quiet = view_with(
        *base, (NOW - 120 * DAY_MS, "payee_history", PAYEE, si.LAST_PAID, "max", NOW - 120 * DAY_MS)
    )
    [found] = payee_history_evidence(quiet, PAYEE, NOW, "e9")
    assert (found["code"], found["params"]["days"]) == ("PAYEE_DORMANT_THEN_ACTIVE", "120")
    spent = NOW - 10 * DAY_MS  # the holder sent money out ten days ago: not dormant
    busy = view_with(
        *base, (spent, "payee_history", "principal:C1001", si.PAID_OUT, "append", spent)
    )
    assert codes(busy) == set()


def test_receipts_that_leave_within_the_hour_twice_are_a_pass_through():
    opened, t = NOW - 30 * DAY_MS, NOW - 5 * DAY_MS
    writes = [(opened, "payee_history", PAYEE, si.HOLDER, "set", "C1001")]
    for received, left in ((t, t + 12 * 60_000), (t + DAY_MS, t + DAY_MS + 40 * 60_000)):
        writes += [
            (received, "payee_history", PAYEE, si.PAID_IN, "append", received),
            (left, "payee_history", "principal:C1001", si.PAID_OUT, "append", left),
        ]
    found = payee_history_evidence(view_with(*writes), PAYEE, NOW, "e9")
    assert [(i["code"], i["params"]) for i in found] == [("PAYEE_PASS_THROUGH", {"minutes": "40"})]
    once = view_with(*writes[:3])  # one quick hop is chance, not a pattern
    assert codes(once) == set()


def test_the_watchlist_counts_only_from_its_listing_time():
    assert codes(view_with((NOW - 1, "mule_watchlist", PAYEE, si.LISTED, "set", NOW - 1))) == {
        "PAYEE_ON_WATCHLIST"
    }
    store = StateStore()
    store.schedule([Write(NOW + 1, "mule_watchlist", PAYEE, si.LISTED, "set", NOW + 1, "t")])
    assert payee_history_evidence(store.view(NOW), PAYEE, NOW, "e9") == []  # listed later


def test_the_background_check_follows_only_a_hold_with_no_name_and_no_support():
    tx = {"event_id": "e9"}
    bare = [item("FIRST_TIME_PAYEE", ["e9"]), item("NAME_LOOKUP_UNAVAILABLE", ["e8"])]
    assert no_name_hold(tx, PAYEE, bare, "hold")["code"] == "TEST_CREDIT_SENT"
    assert no_name_hold(tx, "bbps:citypower/1", bare, "hold")["code"] == "COOLING_OFF_APPLIED"
    assert no_name_hold(tx, PAYEE, bare, "step_up") is None
    assert no_name_hold(tx, PAYEE, [*bare, item("PAYEE_FROM_MANDATE", ["e9"])], "hold") is None
    assert no_name_hold(tx, PAYEE, [*bare, item("NAME_MISMATCH", ["e8"])], "hold") is None
    assert no_name_hold(None, None, bare, "hold") is None


def golden(name):
    folder = next((ROOT / "contracts" / "golden").glob(f"{name}*"))
    expected = json.loads((folder / "expected.json").read_text("utf-8"))
    return expected, json.loads((folder / "log.json").read_text("utf-8"))


def test_a_mismatch_sharing_the_customers_surname_is_softened_and_the_decision_holds_up():
    expected, log = golden("G03")
    lookup = next(e for e in log if e["event_type"] == "name_lookup")
    lookup["name_lookup"] = {**lookup["name_lookup"], "result": "no_match",
                             "shares_customer_surname": True}  # fmt: skip
    decision = score(log, golden_view(expected.get("store_facts", {}), log))
    cited = {i["code"] for i in decision["details"]["evidence"]}
    assert "NAME_MISMATCH_SHARED_SURNAME" in cited and "NAME_MISMATCH" not in cited
    assert decision_problems(decision) == []


def test_a_no_name_hold_carries_its_background_check_and_keeps_the_contract():
    expected, log = golden("G03")
    view = golden_view(expected.get("store_facts", {}), log)
    # The trained fusion may go stricter than the hold (G03 blocks on its hijack moment since
    # 3.18); the fallback rule itself is pinned by the unit test above.
    held = score(log, view)  # the bill fetch's matching amount is support: no background check
    assert held["action"] in ("hold", "block")
    assert not {i["code"] for i in held["details"]["evidence"]} & BACKGROUND
    # Without the name check and the bill fetch nothing speaks for the payee: still a hold, and
    # the bank is told to cool the payment off (a bill can't take a ₹1 test credit).
    bare = [e for e in log if e["event_type"] not in ("name_lookup", "bill_fetch")]
    decision = score(bare, golden_view(expected.get("store_facts", {}), bare))
    assert decision["action"] in ("hold", "block") and decision_problems(decision) == []
    cited = [i["code"] for i in decision["details"]["evidence"]]
    expected_background = ["COOLING_OFF_APPLIED"] if decision["action"] == "hold" else []
    assert [c for c in cited if c in BACKGROUND] == expected_background
