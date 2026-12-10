"""Tests for the bank's display helpers (how money, dates and ids look on screen).

The expected strings are written from the Indian convention itself (a lakh is 1,00,000 and
a crore is 1,00,00,000), not copied from the code's output.
"""

from __future__ import annotations

import pytest

from bank.app.display import (
    bank_date,
    grouped_digits,
    humanise,
    indian_amount,
    initials,
    rail_label,
)


@pytest.mark.parametrize(
    ("amount", "shown"),
    [
        (0, "0.00"),
        (0.5, "0.50"),
        (999, "999.00"),
        (1000, "1,000.00"),
        (84500, "84,500.00"),
        (99999.99, "99,999.99"),
        (100000, "1,00,000.00"),  # one lakh
        (150000, "1,50,000.00"),
        (1234567.8, "12,34,567.80"),
        (10000000, "1,00,00,000.00"),  # one crore
        (-1234.5, "-1,234.50"),
    ],
)
def test_indian_amount_groups_like_indian_banks(amount: float, shown: str) -> None:
    assert indian_amount(amount) == shown


def test_indian_amount_never_crashes_on_a_broken_balance() -> None:
    # A NaN balance is a known bank bug (CONTEXT §6); the page must still render.
    assert indian_amount(float("nan")) == "nan"
    assert indian_amount(float("inf")) == "inf"


def test_bank_date_puts_the_day_first() -> None:
    assert bank_date("2026-12-08 18:15") == "08 Dec 2026, 18:15"
    assert bank_date("2026-12-08 18:15", "day") == "08 Dec 2026"
    assert bank_date("2026-12-08 18:15", "time") == "18:15"
    assert bank_date("2026-12-20") == "20 Dec 2026"
    # A chat timestamp is only a time; anything unrecognised is shown unchanged.
    assert bank_date("09:30") == "09:30"
    assert bank_date("") == ""


def test_small_helpers() -> None:
    assert grouped_digits("500010000101") == "5000 1000 0101"
    assert grouped_digits("KYAB0000101") == "KYAB0000101"
    assert rail_label("upi") == "UPI"
    assert rail_label("bbps") == "BBPS"
    assert rail_label("generic") == "Account + IFSC"
    assert initials("Meera Sharma") == "MS"
    assert initials("Demo FreshMart Groceries") == "DG"
    assert initials("Rohan Verma (Savings)") == "RV"
    assert initials("") == "?"
    assert humanise("home_appliances") == "Home appliances"
