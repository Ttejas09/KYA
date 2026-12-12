"""The payee name check (jobs/name_lookup, design p.18): Indian-name variation, the shared
surname, and availability below 100%."""

from __future__ import annotations

import pytest

from jobs.name_lookup import (
    AVAILABILITY,
    compare_names,
    lookup_answers,
    name_check,
    name_words,
    shares_surname,
)


@pytest.mark.parametrize(
    ("expected", "holder"),
    [
        ("Ramesh Kumar", "ramesh kumar"),
        ("Kumar Ramesh", "Ramesh Kumar"),  # word order
        ("Shri Ramesh Kumar", "Ramesh Kumar"),  # honorific
        ("Mohd. Irfan", "Mohammed Irfan"),  # one name, several spellings
        ("Md Irfan", "Muhammad Irfan"),
        ("Pooja Sheela", "Puja Shila"),  # oo/u, ee/i, sh/s
        ("Lakshmi Iyer", "Laxmi Iyer"),
        ("Aarav Mehta", "Aarav Mehta (CityPower)"),  # the biller's tag is not the holder
    ],
)
def test_the_same_person_written_differently_matches(expected, holder):
    assert compare_names(expected, holder) == "match"


@pytest.mark.parametrize(
    ("expected", "holder"),
    [
        ("R. Kumar", "Ramesh Kumar"),  # an initial
        ("Ramesh Kumar", "Ramesh Kumar Sharma"),  # a middle name left out
        ("Rames Kumar", "Ramesh Kumar Verma"),  # one letter off, plus a word more
        ("Demo Chai Corner", "Demo Chai Corner Supply"),  # a shop's shorter name
    ],
)
def test_near_spellings_and_initials_are_a_close_match(expected, holder):
    assert compare_names(expected, holder) == "close_match"


@pytest.mark.parametrize(
    ("expected", "holder"),
    [
        ("Ramesh Kumar", "Suresh Patel"),
        ("Electricity Board", "Ravi Shankar"),
        ("Ramesh Kumar", "Ramesh Sharma"),  # a first name in common isn't enough
        ("R K", "Ramesh Kumar"),  # initials alone never vouch for a name
    ],
)
def test_other_names_do_not_match(expected, holder):
    assert compare_names(expected, holder) == "no_match"


def test_nothing_to_compare_is_unavailable_never_a_match():
    assert compare_names("", "Ramesh Kumar") == "unavailable"
    assert compare_names("Ramesh Kumar", None) == "unavailable"
    assert name_words("Dr. (Mrs.)") == []


def test_a_relatives_bill_shares_the_customers_surname():
    assert shares_surname("Priya Mehta", "Aarav Mehta (CityPower)")
    assert not shares_surname("Priya Nair", "Aarav Mehta")
    payee = next(p for p in (f"bbps:citypower/{n}" for n in range(100)) if lookup_answers(p))
    check = name_check(payee, "Priya Mehta", "Aarav Mehta", "Priya Mehta")
    assert (check.result, check.shares_surname) == ("no_match", True)
    stranger = name_check(payee, "Priya Mehta", "Ravi Shankar", "Priya Mehta")
    assert (stranger.result, stranger.shares_surname) == ("no_match", False)


def test_availability_is_below_100_percent_and_the_same_every_time():
    payees = [f"upi:person{n}@okfake" for n in range(5000)]
    answered = [lookup_answers(p) for p in payees]
    assert abs(sum(answered) / len(payees) - AVAILABILITY) < 0.02
    assert answered == [lookup_answers(p) for p in payees]  # seeded: a replay agrees
    silent = payees[answered.index(False)]
    assert name_check(silent, "A B", "A B", "C D").result == "unavailable"


def test_only_the_category_leaves_the_check():
    check = name_check("upi:x@okfake", "Ramesh Kumar", "Ramesh Kumar", "Ramesh Kumar")
    assert set(vars(check)) == {"result", "shares_surname"}  # never a name (invariant 10)
