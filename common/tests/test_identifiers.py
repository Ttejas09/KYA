"""Payee identifiers (common/identifiers.py, design p.11 payee binding, p.16 payee origin)."""

from __future__ import annotations

import json

import pytest

from common.contracts import CONTRACTS_DIR
from common.identifiers import (
    account_payee,
    biller_payee,
    merchant_payee,
    normalise_payee_id,
    upi_payee,
)


def test_upi_ids_are_lower_cased_and_trimmed():
    assert upi_payee(" Ramesh.K@OKFake\n") == "upi:ramesh.k@okfake"


def test_account_number_is_joined_to_an_upper_case_ifsc():
    assert account_payee("5010 0012-345678", " fake0000123") == "acct:50100012345678@FAKE0000123"


def test_biller_and_consumer_number():
    assert biller_payee("CityPower", "123 456 789") == "bbps:citypower/123456789"
    assert biller_payee("citypower", "ab-12") == "bbps:citypower/AB-12"


def test_merchant_ids_are_lower_cased():
    assert merchant_payee("M-0042") == "merchant:m-0042"


@pytest.mark.parametrize(
    "build, args",
    [
        (upi_payee, ("",)),
        (upi_payee, ("ramesh",)),  # no provider
        (upi_payee, ("a@b@c",)),
        (upi_payee, ("ramesh@",)),
        (upi_payee, ("rämesh@okfake",)),
        (upi_payee, ("ramesh k@okfake",)),  # joining would make a different, valid UPI id
        (account_payee, ("12345", "KYAB 0000303")),  # a space inside a code
        (biller_payee, ("city power", "123")),
        (merchant_payee, ("m 42",)),
        (account_payee, ("", "FAKE0000123")),
        (account_payee, ("12a45", "FAKE0000123")),
        (account_payee, ("12345", "FAKEO000123")),  # letter O, not zero: RBI's own warning
        (account_payee, ("12345", "FAK0000123")),  # 10 characters
        (account_payee, ("12345", "FAKE00001234")),  # 12 characters
        (account_payee, ("12345", "1AKE0000123")),  # the bank code is 4 letters
        (biller_payee, ("city/power", "123")),
        (biller_payee, ("citypower", "12/34")),  # "/" separates biller from consumer
        (biller_payee, ("citypower", "")),
        (merchant_payee, ("",)),
        (upi_payee, (None,)),
        (account_payee, (12345, "FAKE0000123")),
    ],
)
def test_anything_that_cannot_be_a_payee_is_refused(build, args):
    with pytest.raises(ValueError):
        build(*args)


@pytest.mark.parametrize(
    "messy, clean",
    [
        ("upi:Ramesh@OKFake", "upi:ramesh@okfake"),
        ("UPI: ramesh@okfake ", "upi:ramesh@okfake"),  # spaces around a part are trimmed
        ("acct:5010 0012 3456@FAKE0000123", "acct:501000123456@FAKE0000123"),
        ("acct:50100012345678@fake0000123", "acct:50100012345678@FAKE0000123"),
        ("bbps:CityPower/123456789", "bbps:citypower/123456789"),
        ("merchant:M-0042", "merchant:m-0042"),
    ],
)
def test_existing_ids_are_rewritten_in_their_one_spelling(messy, clean):
    assert normalise_payee_id(messy) == clean
    assert normalise_payee_id(clean) == clean  # normalising twice changes nothing


@pytest.mark.parametrize(
    "payee_id",
    [
        "ramesh@okfake",
        "iban:DE89",
        "acct:50100012345678",
        "bbps:citypower",
        "upi:",
        "upi:ram esh@okfake",
        None,
    ],
)
def test_malformed_ids_are_refused(payee_id):
    with pytest.raises(ValueError):
        normalise_payee_id(payee_id)


def payee_ids_in(value, key=None):
    """Every payee id in a JSON document: payee_id fields, bound payees, quoted identifiers."""
    if isinstance(value, dict):
        for field, item in value.items():
            yield from payee_ids_in(item, field)
    elif isinstance(value, list):
        for item in value:
            yield from payee_ids_in(item, key)
    elif key in ("payee_id", "allowed_payees", "identifiers") and isinstance(value, str):
        yield value


@pytest.mark.parametrize("name", ["all_event_types.json", "mandate.example.json"])
def test_every_payee_id_in_the_examples_is_already_normalised(name):
    document = json.loads((CONTRACTS_DIR / "examples" / name).read_text("utf-8"))
    found = list(payee_ids_in(document))
    assert found, f"no payee ids found in {name}"
    for payee_id in found:
        assert normalise_payee_id(payee_id) == payee_id
