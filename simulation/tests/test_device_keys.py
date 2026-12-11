"""Customers' device keys (PLAN 1.7): fixed per device, public half only in the bank's record."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from common.contracts import SCHEMA_FILES, load_schema
from common.ed25519 import mandate_signature_valid, public_jwk, synthetic_key
from common.jwk import jwk_thumbprint
from simulation.principals import device_keys
from simulation.principals.device_keys import device_key, device_key_id, device_key_record

EXAMPLE_MANDATE = Path(__file__).resolve().parents[2] / "contracts/examples/mandate.example.json"


def test_device_1_is_the_key_every_signed_example_already_uses() -> None:
    # The example mandate was signed in step 1.1 by C0042's key; device 1 must still be that key.
    example = json.loads(EXAMPLE_MANDATE.read_text(encoding="utf-8"))
    assert device_key_id("C0042") == example["principal_key_id"]
    record = device_key_record("C0042", 1, added_at=1_700_000_000_000)
    assert mandate_signature_valid(example, record["key"])


def test_each_device_has_its_own_fixed_key() -> None:
    # The labels are written out by hand here, independently of the code under test.
    assert device_key_id("C0042", 2) == public_jwk(synthetic_key("principal C0042 device 2"))["kid"]
    assert device_key_id("C0042", 1) != device_key_id("C0042", 2)
    assert device_key_id("C0042", 2) != device_key_id("C0043", 2)
    # The same customer and device give the same key on every call (and every laptop).
    assert device_key("C0042", 3).private_bytes_raw() == device_key("C0042", 3).private_bytes_raw()


@pytest.mark.parametrize("bad_id", ["C0042 device 2", "", " C0042", "C0042\n", 42, None])
def test_customer_ids_that_could_collide_are_refused(bad_id: object) -> None:
    # "C0042 device 2" would otherwise get exactly the label of C0042's second phone.
    with pytest.raises(ValueError):
        device_key(bad_id, 1)  # type: ignore[arg-type]


@pytest.mark.parametrize("bad_device", [0, -1, True, 1.0, "1", None])
def test_device_numbers_start_at_1(bad_device: object) -> None:
    with pytest.raises(ValueError):
        device_key("C0042", bad_device)  # type: ignore[arg-type]


def test_the_customer_id_rule_is_the_contracts_own() -> None:
    contract_pattern = load_schema(SCHEMA_FILES["base"])["$defs"]["id"]["pattern"]
    assert contract_pattern == "^" + device_keys._PRINCIPAL_ID.pattern + "$"


def test_the_bank_keeps_only_the_public_half() -> None:
    record = device_key_record("C0101", 2, added_at=1_700_000_000_000, revoked_at=1_800_000_000_000)
    assert set(record) == {"principal_id", "device", "key", "added_at", "revoked_at"}
    assert "d" not in record["key"]  # a private key never leaves the phone
    assert record["key"]["kid"] == jwk_thumbprint(record["key"]) == device_key_id("C0101", 2)
    assert (record["principal_id"], record["device"]) == ("C0101", 2)
    assert (record["added_at"], record["revoked_at"]) == (1_700_000_000_000, 1_800_000_000_000)


@pytest.mark.parametrize("revoked_at", [1_700_000_000_000, 1_600_000_000_000])
def test_a_key_is_revoked_after_it_was_added(revoked_at: int) -> None:
    with pytest.raises(ValueError):
        device_key_record("C0101", 1, added_at=1_700_000_000_000, revoked_at=revoked_at)
