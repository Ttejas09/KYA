"""Blast radius (design p.16): the smaller of the period cap over the periods left and the
per-payment cap times the daily count over the days left; bound payees put nothing at risk.

Every expected figure below is worked out by hand in its comment, not from the code.
"""

from __future__ import annotations

from datetime import datetime

import pytest

from common.blast_radius import blast_radius, periods_touched
from common.state_items import IST


def ist(text: str) -> int:
    return int(datetime.fromisoformat(text).replace(tzinfo=IST).timestamp() * 1000)


def mandate(**changes) -> dict:
    base = {
        "allowed_payees": [],
        "period": "month",
        "max_total_per_period": 5_000,
        "max_amount_per_txn": 2_000,
        "max_txn_per_day": 1,
        "valid_from": ist("2026-11-01T00:00:00"),
        "expires_at": ist("2026-12-01T00:00:00"),
    }
    return {**base, **changes}


def test_a_month_cap_wins_over_thirty_days_of_payments():
    # Usable 1-30 Nov: one month left (₹5,000); 30 days × 1 × ₹2,000 = ₹60,000. The smaller wins.
    r = blast_radius(mandate(), ist("2026-11-01T10:00:00"))
    assert (r.movable_inr, r.at_risk_inr, r.periods_left, r.days_left) == (5_000, 5_000, 1, 30)


def test_the_daily_path_wins_when_it_is_smaller():
    # Weekly ₹10,000, ₹500 a payment, 2 a day; usable Wed 4 Nov to Sun 15 Nov: 12 days and two
    # weeks (starting Mon 2 and Mon 9). Weeks: 2 × ₹10,000 = ₹20,000; days: 12 × 2 × ₹500 = ₹12,000.
    m = mandate(period="week", max_total_per_period=10_000, max_amount_per_txn=500,
                max_txn_per_day=2, valid_from=ist("2026-11-02T00:00:00"),
                expires_at=ist("2026-11-16T00:00:00"))  # fmt: skip
    r = blast_radius(m, ist("2026-11-04T09:00:00"))
    assert (r.movable_inr, r.periods_left, r.days_left) == (12_000, 2, 12)


def test_what_is_already_spent_comes_off_today_and_this_period():
    m = mandate(period="week", max_total_per_period=10_000, max_amount_per_txn=500,
                max_txn_per_day=2, valid_from=ist("2026-11-02T00:00:00"),
                expires_at=ist("2026-11-16T00:00:00"))  # fmt: skip
    # Both of today's payments used, ₹9,500 spent this week. Days: 0 + 11 × 2 × ₹500 = ₹11,000.
    # Weeks: (₹10,000 - ₹9,500) + ₹10,000 = ₹10,500. The smaller: ₹10,500.
    r = blast_radius(m, ist("2026-11-04T09:00:00"), paid_today=2, spent_paise=950_000)
    assert r.movable_inr == 10_500


def test_bound_payees_can_move_money_but_put_none_of_it_at_risk():
    r = blast_radius(mandate(allowed_payees=["bbps:citypower/123456789"]), ist("2026-11-05T10:00"))
    assert r.bound and r.movable_inr == 5_000 and r.at_risk_inr == 0


def test_an_expired_mandate_moves_nothing_and_a_future_one_counts_from_its_start():
    assert blast_radius(mandate(), ist("2026-12-01T00:00:00")).movable_inr == 0  # at expiry
    early = blast_radius(mandate(), ist("2026-10-20T10:00:00"), paid_today=1, spent_paise=500_000)
    assert (early.movable_inr, early.days_left) == (5_000, 30)  # nothing was spent before it began


def test_the_last_day_ends_a_millisecond_before_expiry():
    # Expiring at midnight starting 1 Dec, the last usable day is 30 Nov, not 1 Dec.
    r = blast_radius(mandate(period="day", max_total_per_period=3_000), ist("2026-11-30T09:00"))
    assert (r.days_left, r.periods_left, r.movable_inr) == (1, 1, 2_000)


def test_periods_are_calendar_periods():
    d = datetime.fromisoformat
    assert periods_touched("week", d("2026-11-01").date(), d("2026-11-02").date()) == 2  # Sun, Mon
    assert periods_touched("week", d("2026-11-02").date(), d("2026-11-08").date()) == 1
    assert periods_touched("month", d("2026-11-30").date(), d("2027-01-01").date()) == 3
    with pytest.raises(ValueError):
        periods_touched("fortnight", d("2026-11-01").date(), d("2026-11-02").date())


def test_a_mandate_expiring_after_the_year_9999_still_has_a_figure():
    # The format sets no last date; the daily path then dwarfs the month path.
    far = mandate(expires_at=10**16)  # about the year 318857
    r = blast_radius(far, ist("2026-11-01T10:00:00"))
    assert r.movable_inr > 5_000 and r.days_left > 2_900_000


def test_india_dates_match_the_calendar():
    from common.blast_radius import _india_date

    assert str(_india_date(ist("2026-11-01T23:59:59.999"))) == "2026-11-01"
    assert str(_india_date(ist("2026-11-02T00:00:00"))) == "2026-11-02"
    assert str(_india_date(ist("1970-01-01T05:30:00"))) == "1970-01-01"
