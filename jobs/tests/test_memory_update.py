"""Cross-session memory (PLAN 3.15): what the updater writes, read back as of later moments."""

from __future__ import annotations

from common import state_items as si
from common.near_copies import near_copies, visit_minhash, visit_shingles
from common.state_store import StateStore
from jobs.memory_update import MemoryUpdater, consumer_number

T0 = 1_793_000_000_000  # a moment in Nov 2026
MIN = 60_000
MULE = "upi:mule01@okfake"


def visit(sid, start, payer=None, payee=None, outcome="executed", device="dh_1", gaps=None):
    """A small bank visit: a login page, clicks, and maybe one payment with its outcome."""
    gaps = gaps or [900, 1200, 700, 2500, 400]
    events, at = [], start
    for n, gap in enumerate(gaps):
        at += gap
        events.append(
            {
                "event_id": f"{sid}-{n}",
                "session_id": sid,
                "timestamp_ms": at,
                "event_type": "page_view" if n == 0 else "click",
                "page": "/transfer",
                "device": {"device_hash": device},
                "client": {"network_hash": "nh_1"},
            }
        )
    if payee:
        at += 1000
        tx = f"{sid}-tx"
        events.append(
            {
                "event_id": tx,
                "session_id": sid,
                "timestamp_ms": at,
                "event_type": "transaction",
                "page": "/transfer",
                "principal_id": payer,
                "transaction": {"payee_id": payee, "amount": 10_000.0},
            }
        )
        events.append(
            {
                "event_id": f"{sid}-out",
                "session_id": sid,
                "timestamp_ms": at + 5,
                "event_type": "payment_outcome",
                "payment_outcome": {"transaction_event_id": tx, "status": outcome},
            }
        )
    return events


def observe(store, memory, log):
    store.apply(memory.writes(log, store.written))


def test_distinct_payers_are_counted_once_each_and_age_out_of_the_window():
    store, memory = StateStore(), MemoryUpdater()
    for n, payer in enumerate(["C1", "C2", "C3", "C2"]):  # C2 pays twice: one payer
        observe(store, memory, visit(f"S{n}", T0 + n * 10 * MIN, payer, MULE))
    later = T0 + 2 * 3_600_000
    facts = si.payee_memory(store.view(later), MULE)
    assert facts["distinct_payers_24h"] == 3
    assert facts["payments_24h"] == 4  # count-min: every payment
    assert si.payee_memory(store.view(T0 + 27 * 3_600_000), MULE) == {}  # a day on: nothing


def test_a_payment_kya_blocked_still_shows_the_mule_being_paid():
    store, memory = StateStore(), MemoryUpdater()
    for n in range(3):
        observe(store, memory, visit(f"S{n}", T0 + n * MIN, f"C{n}", MULE, outcome="blocked"))
    assert si.payee_memory(store.view(T0 + 3_600_000), MULE)["distinct_payers_24h"] == 3


def test_bill_payments_are_counted_per_consumer_number_whichever_biller():
    store, memory = StateStore(), MemoryUpdater()
    observe(store, memory, visit("S1", T0, "C1", "bbps:citypower/AB123"))
    observe(store, memory, visit("S2", T0 + MIN, "C2", "bbps:othergas/AB123"))
    assert consumer_number("bbps:citypower/AB123") == "AB123"
    assert si.consumer_payments_24h(store.view(T0 + 3_600_000), "AB123") == 2


def test_signups_from_one_device_are_counted_within_three_hours():
    store, memory = StateStore(), MemoryUpdater()
    for n in range(4):
        log = visit(f"S{n}", T0 + n * 20 * MIN, gaps=[500 * (n + 1), 3000, 9000])
        log[-1] = {**log[-1], "event_type": "form_submit", "page": "/signup"}
        observe(store, memory, log)
    assert si.device_memory(store.view(T0 + 70 * MIN), "device", "dh_1")["signups_last_3h"] == 4
    assert (
        si.device_memory(store.view(T0 + 5 * 3_600_000), "device", "dh_1")["signups_last_3h"] == 0
    )
    assert si.device_memory(store.view(T0 + 70 * MIN), "network", "nh_1")["signups_last_3h"] == 4


def test_a_script_repeating_one_visit_is_a_near_copy_and_a_different_visit_is_not():
    store, memory = StateStore(), MemoryUpdater()
    gaps = [300, 50, 50, 50, 900, 50, 50, 2000, 50, 50, 50, 300]
    for n in range(4):
        observe(store, memory, visit(f"B{n}", T0 + n * 5 * MIN, device="dh_bot", gaps=gaps))
    # A fifth repeat finds the 4 earlier ones; a person's visit on its own shape finds none.
    fifth = visit("B9", T0 + 30 * MIN, device="dh_bot", gaps=gaps)
    assert near_copies(store.view(T0 + 30 * MIN), visit_minhash(fifth), "B9") == 4
    human = [1800, 7000, 350, 12000, 2600, 90, 40000, 1100, 5200, 640, 3300, 15000]
    person = visit("H1", T0 + 40 * MIN, device="dh_person", gaps=human)
    assert near_copies(store.view(T0 + 40 * MIN), visit_minhash(person), "H1") == 0
    assert len(visit_shingles(visit("x", T0, gaps=gaps))) > 3


def test_money_in_from_many_payers_is_read_back_as_pass_through():
    store, memory = StateStore(), MemoryUpdater({MULE: "C1301"})
    for n in range(3):
        observe(store, memory, visit(f"S{n}", T0 + n * 10 * MIN, f"C{n}", MULE))
    observe(store, memory, visit("S9", T0 + 40 * MIN, "C9", MULE, outcome="declined"))
    facts = si.principal_memory(store.view(T0 + 60 * MIN), "C1301")
    assert facts["payers_recent"] == 3 and facts["received_recent_inr"] == 30_000.0
    assert 50 <= facts["recent_minutes"] <= 60
    assert si.principal_memory(store.view(T0 + 60 * MIN), "C1") == {}


def test_observing_a_visit_twice_changes_nothing():
    store, memory = StateStore(), MemoryUpdater()
    log = visit("S1", T0, "C1", MULE)
    observe(store, memory, log)
    assert memory.writes(log, store.written) == []


def test_the_reads_take_well_under_a_millisecond():
    import time

    store, memory = StateStore(), MemoryUpdater({MULE: "C1301"})
    for n in range(48):  # two days of hourly payments: full windows to read
        observe(store, memory, visit(f"S{n}", T0 + n * 3_600_000, f"C{n}", MULE))
    view = store.view(T0 + 49 * 3_600_000)
    started = time.perf_counter()
    for _ in range(200):
        si.payee_memory(view, MULE)
        si.device_memory(view, "device", "dh_1")
        si.principal_memory(view, "C1301")
    assert (time.perf_counter() - started) / 200 < 0.001
