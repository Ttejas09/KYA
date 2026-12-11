"""The principal profile features of PLAN 3.12 (design p.18) not built with the scoring core:
an unusual hour for this customer, and an agent this customer has never used before.

Each test takes golden G02 (agent A0007 paying C0101's CityPower bill inside its mandate) and
changes only the facts the store holds about C0101.
"""

from __future__ import annotations

import copy
import json

from common import state_items as si
from engine import score
from engine.lanes import unusual_hour
from engine.tests.golden_store import golden_view
from engine.tests.test_goldens import GOLDEN

FOLDER = next(f for f in GOLDEN if f.name.startswith("G02"))
LOG = json.loads((FOLDER / "log.json").read_text("utf-8"))
FACTS = json.loads((FOLDER / "expected.json").read_text("utf-8"))["store_facts"]
PAY_MS = [e for e in LOG if e["event_type"] == "transaction"][-1]["timestamp_ms"]
PAY_HOUR = si.india_hour_and_weekday(PAY_MS)[0]


def codes_with(**customer) -> set[str]:
    facts = copy.deepcopy(FACTS)
    facts["C0101"].update(customer)
    decision = score(LOG, golden_view(facts, LOG))
    return {i["code"] for i in decision["details"]["evidence"]}


def hours_text(start: int, end: int) -> str:
    return f"{start % 24:02d}:00-{end % 24:02d}:00"


def test_a_payment_far_from_the_customers_usual_hours_is_unusual():
    far = PAY_HOUR + 6  # six hours away: nothing within an hour of the payment
    assert "UNUSUAL_HOUR" in codes_with(usual_hours_ist=hours_text(far, far + 4))
    assert "UNUSUAL_HOUR" not in codes_with(usual_hours_ist=hours_text(PAY_HOUR, PAY_HOUR + 4))


def test_an_hour_next_to_the_usual_ones_is_not_unusual():
    # The customer usually starts an hour after this payment's hour: one hour either side counts.
    assert "UNUSUAL_HOUR" not in codes_with(usual_hours_ist=hours_text(PAY_HOUR + 1, PAY_HOUR + 3))


def test_too_little_history_never_makes_an_hour_unusual():
    hour = si.india_hour_and_weekday(PAY_MS)[0]
    few = ({(hour + 12) % 24: 19}, 19)  # 19 sessions, all far away: not enough to know
    enough = ({(hour + 12) % 24: 20}, 20)
    assert not unusual_hour(few, PAY_MS) and unusual_hour(enough, PAY_MS)
    assert not unusual_hour(None, PAY_MS) and not unusual_hour(({}, 0), PAY_MS)


def test_the_hours_wrap_round_midnight():
    # A payment at 00:xx is next to sessions at 23:xx.
    midnight = PAY_MS - PAY_HOUR * 3_600_000  # the same minute past, at hour 0
    assert si.india_hour_and_weekday(midnight)[0] == 0
    assert not unusual_hour(({23: 30}, 30), midnight)
    assert unusual_hour(({12: 30}, 30), midnight)


def test_an_agent_this_customer_never_used_is_new_for_them():
    assert "NEW_AGENT_FOR_CUSTOMER" in codes_with(agents_used=["A0009"])
    assert "NEW_AGENT_FOR_CUSTOMER" not in codes_with(agents_used=["A0007"])


def test_with_no_record_of_habits_no_agent_is_called_new():
    facts = copy.deepcopy(FACTS)
    del facts["C0101"]["agents_used"]
    decision = score(LOG, golden_view(facts, LOG))
    assert "NEW_AGENT_FOR_CUSTOMER" not in {i["code"] for i in decision["details"]["evidence"]}
