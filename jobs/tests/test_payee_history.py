"""The payee history updater and its seed (jobs/payee_history; store items 7 and 11, PLAN 3.13)."""

from __future__ import annotations

from common import state_items as si
from common.state_store import StateStore
from jobs.payee_history import (
    DAY_MS,
    LISTING_DELAY_DAYS,
    WATCHLIST_SHARE,
    _fraction,
    payee_history_writes,
    seed_writes,
)

T0 = 1_793_000_000_000  # Nov 2026


def visit(pid, end, payments, sid="S-1"):
    return {"session_id": sid, "principal_id": pid, "end_ms": end, "payments": payments}


def pay(payee, ms):
    return {
        "payee_id": payee,
        "ms": ms,
        "category": None,
        "amount_inr": 500.0,
        "action": "transfer",
    }


def test_a_visit_records_its_payees_and_its_money_out_at_the_visits_end():
    writes = payee_history_writes(visit("C1001", T0 + 90, [pay("upi:asha@okfake", T0 + 50)]))
    assert {w.effective_ms for w in writes} == {T0 + 90}  # never before the visit ended
    store = StateStore()
    store.schedule(writes)  # enters the store only once time reaches the visit's end
    assert si.payee_history(store.view(T0 + 90), "upi:asha@okfake")["first_paid_ms"] is None
    facts = si.payee_history(store.view(T0 + 91), "upi:asha@okfake")
    assert (facts["first_paid_ms"], facts["last_paid_ms"], facts["payers"]) == (T0 + 50,) * 2 + (1,)
    assert facts["paid_in_ms"] == (T0 + 50,)
    out = store.view(T0 + 92).record("payee_history", "principal:C1001")
    assert out[si.PAID_OUT] == (T0 + 50,)


def test_shops_and_bills_keep_no_receipt_times_and_payers_count_once():
    v1 = visit("C1001", T0 + 10, [pay("merchant:m-1", T0), pay("merchant:m-1", T0 + 5)])
    v2 = visit("C1002", T0 + 20, [pay("merchant:m-1", T0 + 15)], sid="S-2")
    store = StateStore()
    store.apply(payee_history_writes(v2) + payee_history_writes(v1))  # any order, same store
    facts = si.payee_history(store.view(T0 + 30), "merchant:m-1")
    assert (facts["payers"], facts["first_paid_ms"], facts["paid_in_ms"]) == (2, T0, ())


def customer(pid, opened):
    n = pid[1:]
    return {
        "principal_id": pid,
        "upi_id": f"upi:c{n}@okfake",
        "account": f"acct:5000{n}@KYAB0000101",
        "account_opened_at": opened,
    }


def test_the_seed_names_holders_mule_receipts_and_a_lagging_partial_watchlist():
    mules = [customer(f"C{1301 + n}", T0 + n * DAY_MS) for n in range(60)]
    run_world = {
        "plan": {
            "mule_accounts": mules,
            "mule_received": [{"principal_id": "C1001", "ms": T0, "amount_inr": 40000.0}],
        }
    }
    writes = seed_writes([customer("C1001", T0 - 400 * DAY_MS)], run_world)
    holders = {w.key: w.value for w in writes if w.field == si.HOLDER}
    assert holders["upi:c1001@okfake"] == "C1001" and holders["upi:c1301@okfake"] == "C1301"
    received = [w for w in writes if w.field == si.PAID_IN]
    assert {w.key for w in received} == {"upi:c1001@okfake", "acct:50001001@KYAB0000101"}
    listed = [w for w in writes if w.item == "mule_watchlist" and w.key.startswith("upi:")]
    # Only a share of the mules is ever listed, each days after it began, never before.
    assert 0 < len(listed) < len(mules) + 1
    starts = {c["upi_id"]: c["account_opened_at"] for c in mules} | {"upi:c1001@okfake": T0}
    low, high = LISTING_DELAY_DAYS
    for w in listed:
        assert low * DAY_MS <= w.effective_ms - starts[w.key] <= high * DAY_MS
    share = sum(_fraction(f"watchlist:{c['principal_id']}") < WATCHLIST_SHARE for c in mules)
    assert abs(share / len(mules) - WATCHLIST_SHARE) < 0.2
    assert seed_writes([customer("C1001", T0)], run_world) == seed_writes(
        [customer("C1001", T0)], run_world
    )  # seeded: every laptop builds the same list
