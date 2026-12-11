"""The mandate counter updater (jobs/mandate_counters) and the key and period helpers it uses.

What counts: executed and pending payments, under a well-formed mandate issued to the payment's
own customer, on that exact signed document, on the payment's own India-time day and period;
counted when decided, then corrected to the outcome when the visit ends (contract 1.14.0).
"""

from __future__ import annotations

import copy
import json
from datetime import datetime
from pathlib import Path

from common import state_items as si
from common.state_store import StateStore
from jobs.mandate_counters import counter_writes, decided_writes, nothing_counted

ROOT = Path(__file__).resolve().parents[2]
G02 = next((ROOT / "contracts" / "golden").glob("G02*"))
LOG = json.loads((G02 / "log.json").read_text("utf-8"))
MANDATE = [e for e in LOG if e["event_type"] == "transaction"][-1]["agent_mandate"]


def ist_ms(text: str) -> int:
    return int(datetime.fromisoformat(text).replace(tzinfo=si.IST).timestamp() * 1000)


def visit(*outcomes: str, mandate: dict | None = None, principal: str = "C0101") -> list[dict]:
    """G02's visit with one payment per outcome given, a minute apart."""
    base = [e for e in copy.deepcopy(LOG) if e["event_type"] != "payment_outcome"]
    tx = [e for e in base if e["event_type"] == "transaction"][-1]
    base.remove(tx)
    log = base
    for n, status in enumerate(outcomes):
        pay = {**copy.deepcopy(tx), "event_id": f"e{200 + 2 * n}", "principal_id": principal}
        pay["timestamp_ms"] = tx["timestamp_ms"] + n * 60_000
        if mandate is not None:
            pay["agent_mandate"] = mandate
        outcome = {
            "session_id": tx["session_id"],
            "event_id": f"e{201 + 2 * n}",
            "timestamp_ms": pay["timestamp_ms"] + 5,
            "principal_id": principal,
            "event_type": "payment_outcome",
            "payment_outcome": {
                "transaction_event_id": pay["event_id"],
                "decided_action": "allow",
                "status": status,
            },
        }
        log += [pay, outcome]
    return log


def counts_after(log: list[dict]) -> tuple[int, int]:
    store = StateStore()
    store.apply(counter_writes(log))
    view = store.view(max(e["timestamp_ms"] for e in log) + 1)
    pay_at = [e for e in log if e["event_type"] == "transaction"][0]["timestamp_ms"]
    return si.mandate_counts(view, MANDATE, pay_at)


def test_executed_and_pending_count_declined_and_blocked_do_not():
    log = visit("executed", "pending", "declined", "blocked")
    assert counts_after(log) == (2, 2 * 184_000)  # two payments of ₹1,840, in paise


def test_every_write_takes_effect_when_the_visit_ended():
    log = visit("executed")
    end = max(e["timestamp_ms"] for e in log)
    assert {w.effective_ms for w in counter_writes(log)} == {end}


def test_unreadable_forged_or_someone_elses_mandates_count_nothing():
    assert counter_writes(visit("executed", mandate={"unreadable_mandate": "not_json"})) == []
    assert counter_writes(visit("executed", mandate={**MANDATE, "period": "fortnight"})) == []
    assert counter_writes(visit("executed", principal="C0102")) == []  # issued to C0101


def test_a_forged_copy_counts_on_its_own_key_never_the_genuine_one():
    forged = {**MANDATE, "max_txn_per_day": 1000}  # the genuine id, a wider limit
    writes = counter_writes(visit("executed", mandate=forged))
    assert writes and {w.key for w in writes} == {si.mandate_key(forged)}
    assert si.mandate_key(forged) != si.mandate_key(MANDATE)
    tampered_signature = {**MANDATE, "signature": "A" + MANDATE["signature"][1:]}
    assert si.mandate_key(tampered_signature) != si.mandate_key(MANDATE)
    assert si.mandate_key(copy.deepcopy(MANDATE)) == si.mandate_key(MANDATE)  # same document


def test_a_mandate_that_cannot_be_put_in_signed_form_has_no_key():
    assert si.mandate_key({**MANDATE, "valid_from": 9e15}) is None  # a float: nothing signed it


def test_days_and_periods_are_calendar_periods_in_india_time():
    just_before = ist_ms("2026-11-01T23:59:59.999")  # a Sunday
    midnight = ist_ms("2026-11-02T00:00:00")  # the Monday after
    assert si.india_day(just_before) == "2026-11-01"
    assert si.india_day(midnight) == "2026-11-02"
    assert si.period_id("week", just_before) == "week:2026-10-26"
    assert si.period_id("week", midnight) == "week:2026-11-02"
    assert si.period_id("month", ist_ms("2026-11-30T23:59:59")) == "month:2026-11"
    assert si.period_id("month", ist_ms("2026-12-01T00:00:00")) == "month:2026-12"
    assert si.period_id("day", midnight) == "day:2026-11-02"


def test_a_payment_counts_on_its_own_day_even_if_its_visit_ends_the_next():
    log = visit("executed")
    pay = [e for e in log if e["event_type"] == "transaction"][-1]
    late_end = {**log[-1], "event_id": "e900", "timestamp_ms": pay["timestamp_ms"] + 86_400_000}
    writes = counter_writes([*log, late_end])
    assert f"{si.MANDATE_DAY}/{si.india_day(pay['timestamp_ms'])}" in {w.field for w in writes}


# --- the 2.9 review: whose payment, and counting when decided (contract 1.14.0) ---------------
def test_a_payment_counts_for_its_own_customer_even_if_another_signs_in_later():
    log = visit("executed")
    signup = {**log[-1], "event_id": "e900", "event_type": "page_view", "page": "/dashboard",
              "timestamp_ms": log[-1]["timestamp_ms"] + 1_000, "principal_id": "C0104"}  # fmt: skip
    signup.pop("payment_outcome")
    assert counts_after([*log, signup]) == (1, 184_000)


def decided(log: list[dict], action: str, counted=nothing_counted) -> list:
    """What the service writes right after deciding the visit's last payment."""
    sent = [e for e in log if e["event_type"] != "payment_outcome"]
    at = [e for e in sent if e["event_type"] == "transaction"][-1]["timestamp_ms"]
    return decided_writes(sent, action, at, counted)


def test_a_decided_payment_counts_at_its_decision_unless_blocked():
    log = visit("executed")
    pay = [e for e in log if e["event_type"] == "transaction"][-1]
    writes = decided(log, "hold")
    assert {w.effective_ms for w in writes} == {pay["timestamp_ms"]}
    assert {(w.field, w.op, w.value) for w in writes} >= {
        (f"{si.MANDATE_COUNTED}/{pay['session_id']}", "include", pay["event_id"])
    }
    assert decided(log, "block") == []
    assert decided(log, "allow", counted=lambda key, sid: {pay["event_id"]}) == []  # once only


def test_the_visits_end_corrects_the_count_to_the_outcome():
    log = visit("declined")
    pay = [e for e in log if e["event_type"] == "transaction"][-1]
    already = lambda key, sid: {pay["event_id"]}  # noqa: E731 - counted when it was decided
    store = StateStore()
    store.apply(decided(log, "allow"))
    store.apply(counter_writes(log, already))
    view = store.view(max(e["timestamp_ms"] for e in log) + 1)
    assert si.mandate_counts(view, MANDATE, pay["timestamp_ms"]) == (0, 0)
    assert si.counted_in_visit(view, MANDATE, pay["session_id"]) == frozenset()
    assert counter_writes(visit("executed"), already) == []  # moved, and already counted
