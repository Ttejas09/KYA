"""The store's seed and the profile updater, checked against the world's own answers.

How these tests work: they seed a real store from data/state/ (the generated world, hash-pinned
in simulation/tests/test_world.py, plus the committed agent registry; without the runs' edits,
which have tests of their own on a tiny world), then ask views at chosen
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
def seed(tmp_path_factory):
    # The generated world on its own: profiles.json and customers.json are its answers before
    # any run's edits. Once `kya.py merge` has written data/state/run_world.json, the real seed
    # also applies those (consumer numbers renumbered by bill cards, history bills a run paid
    # instead), so it no longer equals these files by design; test_the_runs_edits_reach_the_store
    # checks the edits on a tiny world.
    return world_writes(STATE, data_dir=tmp_path_factory.mktemp("nothing_merged"))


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
    # Only the executed one: a held (pending) payment hasn't happened, and counting it would make
    # a payee KYA held "paid before" next time (the 2.6 review).
    assert [p["payee_id"] for p in visit["payments"]] == ["upi:asha@okfake"]
    assert (visit["start_ms"], visit["end_ms"], visit["device_hash"]) == (1000, 4001, "dh_1")
    writes = profile_writes(visit)
    assert {w.effective_ms for w in writes} == {4001}  # all at the session's end
    store = StateStore()
    store.apply(writes)
    view = store.view(4002)
    assert si.known_devices(view, "C1001") == {"dh_1"}
    assert si.median_inr(view, "C1001") == {"transfer": 500.0}
    assert si.paid_payees(view, "C1001") is None  # no record of habits started for C1001 here


def test_a_visit_with_no_customer_signed_in_updates_no_profile():
    log = [_event(1, 1000, "page_view", page="/login")]
    log[0]["principal_id"] = None
    assert visit_of_bank_log(log) is None


# --- the runs' edits (made-up ones, never the real run_world.json) ----------------------------
DAY = 86_400_000
MAY_1 = 1_777_573_800_000  # 2026-05-01 00:00 India time


def tiny_world(root: Path, run_world: dict | None, runs: list[dict] | None) -> Path:
    """A one-customer world in the generated files' shape, and a merge's edits beside it."""
    state, world = root / "state", root / "state" / "world"
    world.mkdir(parents=True)
    (state / "agent_registry.json").write_text("[]", "utf-8")
    (world / "manifest.json").write_text('{"first_day": "2026-05-01"}', "utf-8")
    customer = {
        "principal_id": "C1001", "upi_id": "upi:kiran@okfake",
        "account": "acct:500000001001@KYAB0000101", "account_opened_at": MAY_1 - 400 * DAY,
        "devices": [], "payees": [],
        "billers": [{"payee_id": "bbps:citypower/111111111", "added_at": MAY_1 - DAY}],
    }  # fmt: skip
    (world / "customers.json").write_text(json.dumps([customer]), "utf-8")
    (world / "payees.json").write_text('{"people": [], "shops": [], "billers": []}', "utf-8")

    def bill(sid, ms):
        pay = {"ms": ms, "action": "bill_payment", "payee_id": "bbps:citypower/111111111",
               "category": "utilities", "amount_inr": 1800.0}  # fmt: skip
        times = {"start_ms": ms - 60_000, "end_ms": ms + 60_000}
        return {"session_id": sid, "principal_id": "C1001", **times, "device": 1,
                "agent_id": None, "payments": [pay]}  # fmt: skip

    history = [bill("H-1", MAY_1 + 5 * DAY), bill("H-2", MAY_1 + 35 * DAY)]
    (world / "history.jsonl").write_text("".join(json.dumps(v) + "\n" for v in history), "utf-8")
    if run_world is not None:
        (state / "run_world.json").write_text(json.dumps(run_world), "utf-8")
    if runs is not None:
        (root / "runs.jsonl").write_text("".join(json.dumps(r) + "\n" for r in runs), "utf-8")
    return state


def test_the_runs_edits_reach_the_store(tmp_path):
    run_world = {
        "plan": {
            "removed_payments": [["H-2", MAY_1 + 35 * DAY]],
            "mule_accounts": [{"upi_id": "upi:mule1301@okfake",
                               "account": "acct:500000001301@KYAB0000101",
                               "account_opened_at": MAY_1 + 50 * DAY}],
        },
        "cards": {
            "renumbered": {"C1001": {"citypower": "222222222"}},
            "payees": {"C1001": [{"payee_id": "UPI:Asha@OKFAKE", "added_at": MAY_1 + 10 * DAY}]},
            "payments": {"C1001": [{"ms": MAY_1 + 12 * DAY, "action": "transfer",
                                    "payee_id": "upi:asha@okfake", "category": None,
                                    "amount_inr": 900.0, "session_id": "E-C1001-1"}]},
        },
    }  # fmt: skip
    signup = {"upi_id": "new.person@okfake", "account_no": "500000009999", "ifsc": "KYAB0000101"}
    runs = [{"at_ms": MAY_1 + 60 * DAY, "new_customers": [signup]}]
    store = StateStore()
    store.schedule(world_writes(tiny_world(tmp_path, run_world, runs)))
    view = store.view(MAY_1 + 61 * DAY)
    # The bill is under the card's consumer number, in the billers and the history alike, and
    # the history's second bill (a run paid it instead) is gone.
    assert si.billers(view, "C1001") == {"bbps:citypower/222222222"}
    assert si.paid_payees(view, "C1001") == {"bbps:citypower/222222222", "upi:asha@okfake"}
    assert view.field("profile", "C1001", "paid/bbps:citypower/222222222") == 1
    assert si.saved_payees(view, "C1001") == {"upi:asha@okfake"}
    assert si.median_inr(view, "C1001") == {"utilities": 1800.0, "transfer": 900.0}
    for payee in ("upi:mule1301@okfake", "upi:new.person@okfake", "acct:500000009999@KYAB0000101"):
        assert "account_opened_ms" in si.payee_facts(view, payee), payee


def test_with_nothing_merged_the_world_is_seeded_as_generated(tmp_path):
    store = StateStore()
    store.schedule(world_writes(tiny_world(tmp_path, None, None)))
    view = store.view(MAY_1 + 61 * DAY)
    assert si.billers(view, "C1001") == {"bbps:citypower/111111111"}
    assert view.field("profile", "C1001", "paid/bbps:citypower/111111111") == 2


def test_an_observed_agent_visit_records_the_agent():
    # The 2.6 review: the updater read `agent_id` inside the signature check's details, where it
    # never is (it sits on the event itself), so "agents used" never grew from observed visits.
    folder = next((ROOT / "contracts" / "golden").glob("G02*"))
    log = json.loads((folder / "log.json").read_text("utf-8"))
    visit = visit_of_bank_log(log)
    assert visit["agent_id"] == "A0007"
    fields = {w.field for w in profile_writes(visit)}
    assert {"agent_sessions/A0007", "agent_first/A0007", "agent_last/A0007"} <= fields


def test_each_customer_signed_in_during_a_visit_gets_their_own_payments():
    # The 2.9 review: a sign-up (or a second login) in the same visit made the last customer's
    # profile receive the first customer's payment.
    from jobs.profile_update import visits_of_bank_log

    paid = {"payee_id": "upi:asha@okfake", "amount": 500.0, "action": "transfer",
            "merchant_category": None}  # fmt: skip
    done = {"transaction_event_id": "e0002", "decided_action": "allow", "status": "executed"}
    log = [
        _event(1, 1000, "page_view", page="/dashboard"),
        _event(2, 2000, "transaction", transaction=paid),
        _event(3, 2001, "payment_outcome", payment_outcome=done),
        {**_event(4, 3000, "page_view", page="/dashboard"), "principal_id": "C1002"},
    ]
    visits = {v["principal_id"]: v for v in visits_of_bank_log(log)}
    assert [p["payee_id"] for p in visits["C1001"]["payments"]] == ["upi:asha@okfake"]
    assert visits["C1002"]["payments"] == []
    assert visits_of_bank_log([{**log[0], "principal_id": None}]) == []


def test_a_later_batch_folds_its_edits_after_the_first(tmp_path):
    """B2 (data/b2) on top of B1: B1's edits stay, B2's are added, nothing else moves."""
    b1 = {"cards": {"payees": {"C1001": [{"payee_id": "upi:asha@okfake", "added_at": MAY_1}]}}}
    state = tiny_world(tmp_path, b1, None)
    later = tmp_path / "b2"
    (later / "state").mkdir(parents=True)
    b2 = {
        "cards": {
            "renumbered": {"C1001": {"citypower": "333333333"}},
            "payees": {"C1001": [{"payee_id": "upi:ravi@okfake", "added_at": MAY_1 + DAY}]},
        }
    }
    (later / "state" / "run_world.json").write_text(json.dumps(b2), "utf-8")
    alone = StateStore()
    alone.schedule(world_writes(state))
    folded = StateStore()
    folded.schedule(world_writes(state, later=(later,)))
    at = MAY_1 + 61 * DAY
    assert si.saved_payees(alone.view(at), "C1001") == {"upi:asha@okfake"}
    assert si.saved_payees(folded.view(at), "C1001") == {"upi:asha@okfake", "upi:ravi@okfake"}
    assert si.billers(folded.view(at), "C1001") == {"bbps:citypower/333333333"}
    # With no later folder, the seed is exactly what it was before folding existed.
    assert world_writes(state, later=()) == world_writes(state)
