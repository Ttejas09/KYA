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
