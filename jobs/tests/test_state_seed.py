"""The store's seed and the profile updater, checked against the world's own answers.

How these tests work: they seed a real store from data/state/ (the generated world, hash-pinned
in simulation/tests/test_world.py, plus the committed agent registry), then ask views at chosen
moments the same questions the world files or the registry already answer:
- the profile of all 300 customers on 1 Nov equals `profiles.json` (simulation's `profile_of`);
- every agent card read through the store equals `AgentRegistry` at the same moment;
- device keys, saved payees and billers appear at their own times and not before.
The world is git-ignored, so without `python kya.py world write` these tests skip.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from common import state_items as si
from common.agent_registry import read_registry
from common.state_store import StateStore
from jobs.profile_update import profile_writes, visit_of_bank_log
from jobs.state_seed import registry_writes, world_writes

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / "data" / "state"
WORLD = STATE / "world"
needs_world = pytest.mark.skipif(
    not (WORLD / "history.jsonl").exists(), reason="world not written (python kya.py world write)"
)


@pytest.fixture(scope="module")
def seed():
    return world_writes(STATE)


def seeded(seed) -> StateStore:
    store = StateStore()
    store.schedule(seed)
    return store


@needs_world
def test_every_profile_on_1_november_equals_the_worlds_own(seed):
    profiles = json.loads((WORLD / "profiles.json").read_text("utf-8"))
    as_of = max(p["as_of_ms"] for p in profiles.values())
    view = seeded(seed).view(as_of)
    assert len(profiles) == 300
    for pid, expected in profiles.items():
        assert si.profile(view, pid) == expected, pid


@needs_world
def test_device_keys_saved_payees_and_billers_appear_at_their_own_time(seed):
    # Every moment a key or payee of these customers changes, and one millisecond after, asked
    # in time order of one store (a store only moves forward).
    customers = json.loads((WORLD / "customers.json").read_text("utf-8"))[:40]
    moments = sorted(
        {d[f] + extra for c in customers for d in c["devices"] for f in ("added_at", "revoked_at")
         if d[f] for extra in (0, 1)}
        | {p["added_at"] + extra for c in customers for p in c["payees"] for extra in (0, 1)}
    )  # fmt: skip
    store = seeded(seed)
    for at in moments:
        view = store.view(at)

        def before(ms, at=at):
            return ms is not None and ms < at

        for customer in customers:
            pid = customer["principal_id"]
            keys = sorted(
                d["key"]["x"]
                for d in customer["devices"]
                if before(d["added_at"]) and not before(d["revoked_at"])
            )
            assert si.device_keys(view, pid) == keys
            saved = {p["payee_id"] for p in customer["payees"] if before(p["added_at"])}
            assert si.saved_payees(view, pid) == saved
            billers = {b["payee_id"] for b in customer["billers"] if before(b["added_at"])}
            assert si.billers(view, pid) == billers


def test_agent_cards_read_through_the_store_equal_the_registry():
    registry = read_registry(STATE / "agent_registry.json")
    cards = json.loads((STATE / "agent_registry.json").read_text("utf-8"))
    store = StateStore()
    store.schedule(registry_writes(STATE / "agent_registry.json"))
    moments = sorted(
        {c["registered_at"] + d for c in cards for d in (0, 1)}
        | {c["revoked_at"] + d for c in cards if c["revoked_at"] for d in (0, 1)}
    )
    assert any(c["revoked_at"] for c in cards)  # the check covers revocations
    for at in moments:
        view = store.view(at)
        for card in cards:
            expected = registry.card(card["agent_id"], at)
            assert _plain(view.agent_card(card["agent_id"])) == expected, (card["agent_id"], at)
            for key in card["keys"]:
                assert _plain(view.agent_card_for_key(key["kid"])) == expected


def _plain(value):
    """A read-only copy from a view, back to plain dicts and lists, to compare."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, tuple):
        return [_plain(v) for v in value]
    return {k: _plain(v) for k, v in value.items()}


# --- the updater on a bank visit --------------------------------------------------------------
def _event(n, ms, kind, **details):
    return {"session_id": "S-1", "event_id": f"e{n:04d}", "timestamp_ms": ms, "event_type": kind,
            "principal_id": "C1001", **details}  # fmt: skip


def test_a_bank_visit_counts_only_payments_that_moved_money():
    def payment(n, ms, payee, amount):
        details = {"payee_id": payee, "amount": amount, "action": "transfer",
                   "merchant_category": None}  # fmt: skip
        return _event(n, ms, "transaction", transaction=details)

    def outcome(n, ms, of, status):
        details = {"transaction_event_id": of, "decided_action": "allow", "status": status}
        return _event(n, ms, "payment_outcome", payment_outcome=details)

    log = [
        _event(1, 1000, "page_view", page="/dashboard", device={"device_hash": "dh_1"}),
        payment(2, 2000, "UPI:Asha@OKFAKE", 500.0),
        outcome(3, 2001, "e0002", "executed"),
        payment(4, 3000, "upi:mallory@okfake", 9000.0),
        outcome(5, 3001, "e0004", "declined"),
        payment(6, 4000, "upi:ravi@okfake", 250.0),
        outcome(7, 4001, "e0006", "pending"),
    ]
    visit = visit_of_bank_log(log)
    assert [p["payee_id"] for p in visit["payments"]] == ["upi:asha@okfake", "upi:ravi@okfake"]
    assert (visit["start_ms"], visit["end_ms"], visit["device_hash"]) == (1000, 4001, "dh_1")
    writes = profile_writes(visit)
    assert {w.effective_ms for w in writes} == {4001}  # all at the session's end
    store = StateStore()
    store.apply(writes)
    view = store.view(4002)
    assert si.known_devices(view, "C1001") == {"dh_1"}
    assert si.median_inr(view, "C1001") == {"transfer": 375.0}
    assert si.paid_payees(view, "C1001") is None  # no record of habits started for C1001 here


def test_a_visit_with_no_customer_signed_in_updates_no_profile():
    log = [_event(1, 1000, "page_view", page="/login")]
    log[0]["principal_id"] = None
    assert visit_of_bank_log(log) is None
