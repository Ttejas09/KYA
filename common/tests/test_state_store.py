"""The state store's rules (contracts/STATE_STORE.md, "The tests the implementation must pass").

How these tests work: each builds a small store by hand, with writes at made-up moments
(T = 1,000,000 ms), and checks what a view as of some moment may and may not see. The fifth
contract test (`payment_outcome` is never read by the scorer) lives with the engine
(engine/tests/test_state_view.py), because it is the engine's rule.
"""

from __future__ import annotations

import pytest

from common.state_store import (
    FutureWriteError,
    StaleViewError,
    StateStore,
    StateView,
    Write,
    read_journal,
    rebuild,
)

T = 1_000_000


def w(ms, field="saved", op="include", value="upi:asha@okfake", key="C1001", item="beneficiaries"):
    return Write(ms, item, key, field, op, value, "test")


# --- contract test 1: a write at T is invisible to a decision at T ----------------------------
def test_a_write_at_t_is_invisible_to_a_decision_at_t():
    store = StateStore()
    store.schedule([w(T - 1, value="upi:before@okfake"), w(T, value="upi:at@okfake")])
    view = store.view(T)
    assert view.field("beneficiaries", "C1001", "saved") == {"upi:before@okfake"}
    # One millisecond later the write at T is in the past, so a new view sees it.
    assert store.view(T + 1).field("beneficiaries", "C1001", "saved") == {
        "upi:before@okfake",
        "upi:at@okfake",
    }


def test_scheduled_writes_wait_for_their_moment():
    store = StateStore()
    store.schedule([w(T + 50_000)])
    assert store.view(T).record("beneficiaries", "C1001") is None
    assert store.latest_ms is None  # the future write is queued, not in the store


# --- contract test 2: a view as of T is refused once a write at T or later exists ------------
def test_a_view_is_refused_once_the_store_holds_a_write_at_or_after_it():
    store = StateStore()
    store.apply([w(T)])
    for moment in (T, T - 1, T - 86_400_000):
        with pytest.raises(FutureWriteError):
            store.view(moment)
    store.view(T + 1)  # strictly after the newest write: allowed


def test_letting_in_scheduled_writes_also_closes_the_past():
    store = StateStore()
    store.schedule([w(T)])
    store.view(T + 10)
    with pytest.raises(FutureWriteError):
        store.view(T)


def test_a_moment_must_be_whole_milliseconds():
    store = StateStore()
    for bad in (1.5, "1000", True, None):
        with pytest.raises(ValueError):
            store.view(bad)


# --- contract test 3: the engine can't write through a view ------------------------------------
def test_a_view_offers_reads_only():
    public = {name for name in dir(StateView) if not name.startswith("_")}
    assert public == {"as_of_ms", "record", "field", "submap", "agent_card", "agent_card_for_key"}


def test_what_a_view_hands_out_is_read_only():
    store = StateStore()
    store.apply([w(T), w(T, field="amounts/utilities", op="append", value=1800, item="profile")])
    view = store.view(T + 1)
    record = view.record("beneficiaries", "C1001")
    with pytest.raises(TypeError):
        record["saved"] = set()  # a read-only mapping
    with pytest.raises(AttributeError):
        record["saved"].add("upi:mallory@okfake")  # a frozenset
    amounts = view.field("profile", "C1001", "amounts/utilities")
    assert amounts == (1800,)  # a tuple: no append
    assert store.view(T + 2).field("beneficiaries", "C1001", "saved") == {"upi:asha@okfake"}


def test_a_view_goes_stale_when_anything_new_arrives():
    store = StateStore()
    store.apply([w(T)])
    view = store.view(T + 1)
    store.apply([w(T + 5, value="upi:later@okfake")])
    with pytest.raises(StaleViewError):
        view.field("beneficiaries", "C1001", "saved")


# --- contract test 4: replaying the journal gives the same store -------------------------------
def test_replaying_the_journal_rebuilds_the_same_store(tmp_path):
    journal = tmp_path / "journal.jsonl"
    seed = [
        w(T - 10, value="upi:seed@okfake"),
        w(T + 30, value="upi:later-seed@okfake"),
        w(T - 10, field="amounts/transfer", op="append", value=2710.5, item="profile"),
    ]
    live = StateStore(journal=journal)
    live.schedule(seed)
    live.view(T)
    live.apply([w(T + 10, field="paid/upi:asha@okfake", op="add", value=1, item="profile")])
    live.view(T + 20)
    live.apply(
        [
            w(T + 40, field="amounts/transfer", op="append", value=499.0, item="profile"),
            w(T + 40, field="paid/upi:asha@okfake", op="add", value=1, item="profile"),
            w(T + 40, field="first_ms", op="min", value=T - 500, item="profile"),
        ]
    )
    assert [x.effective_ms for x in read_journal(journal)] == [T + 10, T + 40, T + 40, T + 40]

    restarted = rebuild(seed, journal)
    assert restarted.latest_ms == live.latest_ms
    assert restarted.snapshot() == live.snapshot()
    with pytest.raises(FutureWriteError):  # still refuses the moments the live store had passed
        restarted.view(T + 40)


def test_order_of_arrival_does_not_change_the_result():
    writes = [
        w(T + 1, field="amounts/transfer", op="append", value=500.0, item="profile"),
        w(T + 2, field="amounts/transfer", op="append", value=120.0, item="profile"),
        w(T + 3, field="paise", op="add", value=50_000, item="profile"),
        w(T + 4, field="paise", op="add", value=12_000, item="profile"),
        w(T + 5, field="first_ms", op="min", value=T + 5, item="profile"),
        w(T + 6, field="first_ms", op="min", value=T + 2, item="profile"),
    ]
    forward, backward = StateStore(), StateStore()
    forward.schedule(writes)
    backward.schedule(reversed(writes))
    forward.advance_to(T + 100)
    backward.advance_to(T + 100)
    assert forward.snapshot() == backward.snapshot()
    assert forward.snapshot()["profile"]["C1001"]["amounts/transfer"] == [120.0, 500.0]


def test_a_missing_journal_is_an_empty_one(tmp_path):
    assert read_journal(tmp_path / "none.jsonl") == []
    assert rebuild([], tmp_path / "none.jsonl").latest_ms is None


# --- the agent registry, item 5 ---------------------------------------------------------------
def test_an_agent_card_is_found_by_key_only_once_registered():
    card = {"agent_id": "A0101", "keys": [{"kid": "kid-1"}], "status": "active"}
    revoked = {**card, "status": "revoked", "revoked_at": T + 100}
    store = StateStore()
    store.schedule(
        [
            Write(T, "agent_registry", "A0101", "card", "set", card, "registry"),
            Write(T + 100, "agent_registry", "A0101", "card", "set", revoked, "registry"),
        ]
    )
    assert store.view(T).agent_card_for_key("kid-1") is None
    assert store.view(T + 1).agent_card_for_key("kid-1")["status"] == "active"
    assert store.view(T + 101).agent_card("A0101")["status"] == "revoked"
    assert store.view(T + 102).agent_card_for_key(["not", "text"]) is None


# --- writes are checked before they can change anything --------------------------------------
@pytest.mark.parametrize(
    "bad",
    [
        dict(ms=1.5),
        dict(item="labels"),
        dict(op="delete"),
        dict(key=""),
        dict(field="amount", op="add", value=1.5),  # floats don't add up the same in any order
        dict(field="amount", op="add", value=True),
        dict(field="amounts/x", op="append", value="1800"),
        dict(op="include", value=["a", "b"]),
        dict(op="set", value=float("nan")),
    ],
)
def test_a_malformed_write_is_refused(bad):
    with pytest.raises(ValueError):
        w(bad.pop("ms", T), **bad)


def test_a_write_survives_the_journal_round_trip():
    original = w(T, field="card", op="set", value={"keys": [{"kid": "k"}], "n": 1})
    assert Write.from_json(original.to_json()) == original


# --- from the independent review (2026-12-11) -------------------------------------------------
def test_a_late_write_takes_effect_from_the_latest_moment_decided(tmp_path):
    # A visit observed only after a later payment was decided must not reach back before that
    # decision, or a replay of it would see a fact the live scorer didn't have (invariant 9).
    journal = tmp_path / "journal.jsonl"
    store = StateStore(journal=journal)
    store.view(5_000)  # a payment decided at 5 s
    applied = store.apply([w(2_000)])  # a visit that ended at 2 s, observed now
    assert [x.effective_ms for x in applied] == [5_000]
    assert [x.effective_ms for x in read_journal(journal)] == [5_000]
    assert store.view(5_001).field("beneficiaries", "C1001", "saved") == {"upi:asha@okfake"}
    # A replay from seed and journal gives the decision at 5 s the store it had: no payee.
    replay = StateStore()
    replay.schedule(read_journal(journal))
    assert replay.view(5_000).field("beneficiaries", "C1001", "saved") is None
    # A write from after every decision keeps its own time.
    assert [x.effective_ms for x in store.apply([w(9_000)])] == [9_000]


def test_a_torn_last_journal_line_is_cut_off_and_a_broken_middle_line_is_an_error(tmp_path):
    journal = tmp_path / "journal.jsonl"
    StateStore(journal=journal).apply([w(1_000), w(2_000)])
    whole = journal.read_bytes()
    journal.write_bytes(whole + b'{"effective_ms": 3000, "it')  # stopped mid-write
    assert [x.effective_ms for x in read_journal(journal)] == [1_000, 2_000]
    assert journal.read_bytes() == whole
    journal.write_bytes(b"not json\n" + whole)
    with pytest.raises(ValueError):
        read_journal(journal)


def test_rebuild_can_let_the_seed_in_up_to_a_start_moment():
    store = rebuild([w(1_000), w(9_000, value="upi:ravi@okfake")], None, as_of_ms=5_000)
    assert [at for at, _, _ in store._pending] == [9_000]  # only the future still waits
    assert store.view(5_000).field("beneficiaries", "C1001", "saved") == {"upi:asha@okfake"}
