"""The mandate's period and daily limits across visits: the updater writes, the engine reads.

Golden G02's mandate allows one payment a day and ₹5,000 a month; its visit pays ₹1,840. Each
test observes earlier visits through jobs/mandate_counters (as POST /observe does), then scores a
later one with a view as of its moment (as POST /score does).
"""

from __future__ import annotations

import copy
import json

from common import state_items as si
from common.state_store import StateStore
from engine import score
from engine.tests.golden_store import REGISTRY_FILE, golden_writes
from engine.tests.test_goldens import GOLDEN
from jobs.mandate_counters import counter_writes

FOLDER = next(f for f in GOLDEN if f.name.startswith("G02"))
LOG = json.loads((FOLDER / "log.json").read_text("utf-8"))
FACTS = json.loads((FOLDER / "expected.json").read_text("utf-8"))["store_facts"]
HOUR, DAY = 3_600_000, 86_400_000


def later(ms: int, status: str = "executed") -> list[dict]:
    """G02's visit `ms` later, ending with the outcome the bank logged for its payment."""
    out = copy.deepcopy(LOG)
    for e in out:
        # The bank gives every visit its own id; a copy sharing G02's would look like the same
        # visit scored twice (an agent challenge's second call), which counts its payment once.
        e["session_id"] = f"{e['session_id']}-{ms}"
        e["timestamp_ms"] += ms
        if e["event_type"] == "payment_outcome":
            e["payment_outcome"]["status"] = status
            e["payment_outcome"]["decided_action"] = "allow" if status == "executed" else "hold"
    return out


def decide(observed: list[list[dict]], visit: list[dict]) -> set[str]:
    store = StateStore()
    store.schedule(si.card_writes(json.loads(REGISTRY_FILE.read_text("utf-8")), "registry"))
    store.schedule(golden_writes(FACTS, LOG[0]["timestamp_ms"]))
    for earlier in observed:
        store.apply(counter_writes(earlier))
    pay = [e for e in visit if e["event_type"] == "transaction"][-1]
    decision = score(visit, store.view(pay["timestamp_ms"]))
    return {i["code"] for i in decision["details"]["evidence"]} | {decision["action"]}


def test_a_second_payment_the_same_day_breaks_the_daily_count():
    first, second = later(0), later(2 * HOUR)
    paid = [[e for e in v if e["event_type"] == "transaction"][-1] for v in (first, second)]
    assert si.india_day(paid[0]["timestamp_ms"]) == si.india_day(paid[1]["timestamp_ms"])
    assert "MANDATE_DAILY_COUNT_EXCEEDED" in decide([first], second)
    assert "MANDATE_WITHIN_SCOPE" in decide([], second)  # alone, it is within every limit


def test_a_declined_payment_does_not_use_up_the_day():
    assert "MANDATE_DAILY_COUNT_EXCEEDED" not in decide([later(0, "declined")], later(2 * HOUR))


def test_the_next_day_is_a_new_day_but_the_month_keeps_adding_up():
    one, two, three = later(0), later(DAY), later(2 * DAY)
    assert "MANDATE_DAILY_COUNT_EXCEEDED" not in decide([one], two)
    codes = decide([one, two], three)  # ₹1,840 × 3 = ₹5,520, above the ₹5,000 month
    assert "MANDATE_PERIOD_LIMIT_EXCEEDED" in codes
    assert "MANDATE_WITHIN_SCOPE" not in codes
    assert {"hold", "block"} & codes  # at least the hold floor


# --- through the service: counted when decided, corrected when the visit ends (contract 1.14.0)
def as_visit(ms: int, session_id: str, outcome: str | None = None) -> list[dict]:
    """G02's visit `ms` later under its own session id; with `outcome`, ending as the bank logged
    it, else as the bank sends it to /score (no outcome yet)."""
    out = later(ms, outcome or "executed")
    if outcome is None:
        out = [e for e in out if e["event_type"] != "payment_outcome"]
    for e in out:
        e["session_id"] = session_id
    return out


def golden_service(tmp_path):
    from fastapi.testclient import TestClient

    from service.app import create_app

    seed = si.card_writes(json.loads(REGISTRY_FILE.read_text("utf-8")), "registry")
    seed += golden_writes(FACTS, LOG[0]["timestamp_ms"])
    journal = tmp_path / "journal.jsonl"
    app = create_app(REGISTRY_FILE.parent, journal=journal, seed=seed, audit=tmp_path / "audit")
    return TestClient(app, raise_server_exceptions=False), seed, journal


def cited(response) -> set[str]:
    assert response.status_code == 200, response.text
    decision = response.json()
    return {i["code"] for i in decision["details"]["evidence"]} | {decision["action"]}


def test_a_visit_never_observed_still_counts_towards_the_next_payment(tmp_path):
    # The review's case: an agent that never logs out (or drops its visit cookie) is never
    # observed, so counting at /observe alone left every payment scored against empty counters.
    client, _, _ = golden_service(tmp_path)
    first = cited(client.post("/score", json={"events": as_visit(0, "S-first")}))
    assert "block" not in first  # held or stepped up: money that may still move
    second = cited(client.post("/score", json={"events": as_visit(2 * HOUR, "S-second")}))
    assert "MANDATE_DAILY_COUNT_EXCEEDED" in second
    assert "MANDATE_WITHIN_SCOPE" not in second


def test_a_payment_that_did_not_move_is_taken_back_off_when_its_visit_ends(tmp_path):
    client, _, _ = golden_service(tmp_path)
    assert client.post("/score", json={"events": as_visit(0, "S-first")}).status_code == 200
    ended = as_visit(0, "S-first", outcome="declined")
    assert client.post("/observe", json={"events": ended}).status_code == 200
    third = cited(client.post("/score", json={"events": as_visit(3 * HOUR, "S-third")}))
    assert "MANDATE_DAILY_COUNT_EXCEEDED" not in third


def test_observing_a_visit_twice_or_after_its_decision_counts_it_once(tmp_path):
    client, _, journal = golden_service(tmp_path)
    assert client.post("/score", json={"events": as_visit(0, "S-first")}).status_code == 200
    ended = as_visit(0, "S-first", outcome="pending")  # held: still counted
    for _ in range(2):
        assert client.post("/observe", json={"events": ended}).status_code == 200
    days = [
        json.loads(line)
        for line in journal.read_text("utf-8").split("\n")
        if line and '"mandate_counters"' in line and '"day/' in line
    ]
    assert sum(w["value"] for w in days) == 1  # counted at its decision, never again


def test_a_decision_that_was_counted_still_replays(tmp_path):
    from common.state_store import replay_store
    from engine.score import replay_problems

    client, seed, journal = golden_service(tmp_path)
    visit = as_visit(0, "S-first")
    assert client.post("/score", json={"events": visit}).status_code == 200
    lines = (tmp_path / "audit").read_text("utf-8").split("\n")
    (record,) = [json.loads(line) for line in lines if line]
    view = replay_store(seed, journal).view(record["decided_at_ms"])
    assert replay_problems(record, visit, view) == []


def test_an_observed_amount_too_large_to_count_is_refused_not_a_crash(tmp_path):
    client, _, _ = golden_service(tmp_path)
    ended = as_visit(0, "S-first", outcome="executed")
    for e in ended:
        if e["event_type"] == "transaction":
            e["transaction"]["amount"] = 1e307  # only a crafted log: the bank refuses it
    assert client.post("/observe", json={"events": ended}).status_code == 400
