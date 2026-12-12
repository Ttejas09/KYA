"""Book 2, chapter 2.6: the real state store, one step at a time, on made-up moments.

This is the books' own script. It drives common/state_store.py at the pin: two seed writes
queued, a view, a visit observed late (its write is restamped to the latest moment decided),
the old view going stale, a refused view, the journal, and a restart that rebuilds the same
store. Ids come from golden G01 (customer C0101, the biller bbps:citypower/123456789); the
moments are made up (T = 1,000,000 ms). It writes only a journal in a temporary folder, which
it deletes.
"""

import tempfile
from pathlib import Path

from common.state_store import (
    FutureWriteError,
    StaleViewError,
    StateStore,
    Write,
    read_journal,
    rebuild,
)

T = 1_000_000
BILL = "bbps:citypower/123456789"


def short(error: Exception) -> str:
    return f"{type(error).__name__}: {error}"


with tempfile.TemporaryDirectory() as folder:
    journal = Path(folder) / "journal.jsonl"
    seed = [
        Write(T - 60_000, "beneficiaries", "C0101", "billers", "include", BILL, "seed"),
        Write(T + 60_000, "profile", "C0101", "sessions", "add", 1, "seed"),
    ]
    store = StateStore(journal=journal)
    store.schedule(seed)
    print(
        f"1. seed queued: {len(store._pending)} writes waiting, latest in store = {store.latest_ms}"
    )

    view = store.view(T)
    print(f"2. view(T): billers = {sorted(view.field('beneficiaries', 'C0101', 'billers'))}")
    print(f"   still waiting: {len(store._pending)}; served_ms = {store.served_ms}")

    late = Write(T - 30_000, "profile", "C0101", f"paid/{BILL}", "add", 1, "S-late")
    applied = store.apply([late])
    print(f"3. a visit that ended at {late.effective_ms} is observed only now")
    print(f"   its write takes effect at {applied[0].effective_ms} (the latest moment decided)")
    print(f"   journal: {journal.read_text('utf-8').strip()}")

    try:
        view.field("beneficiaries", "C0101", "billers")
    except StaleViewError as error:
        print(f"4. the old view, read again -> {short(error)}")
    try:
        store.view(T)
    except FutureWriteError as error:
        print(f"5. view(T) again -> {short(error)}")
    after = store.view(T + 1)
    print(f"6. view(T + 1): paid = {after.submap('profile', 'C0101', 'paid')}")

    again = rebuild(seed, journal)
    same = again.snapshot() == store.snapshot()
    print(f"7. restart: rebuild(seed, journal) gives the same store: {same}")
    try:
        again.view(T)
    except FutureWriteError:
        print("   and still refuses view(T)")
    print(f"   writes read back from the journal: {len(read_journal(journal))}")
