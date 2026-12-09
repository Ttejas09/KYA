"""The canonical form: the exact bytes that get signed (common/canonical.py, design p.11)."""

from __future__ import annotations

import hashlib
import json

import pytest

from common.canonical import MANDATE_LABEL, canonical_bytes, mandate_signing_bytes
from common.contracts import CONTRACTS_DIR

VECTORS = json.loads((CONTRACTS_DIR / "examples" / "canonical_vectors.json").read_text("utf-8"))
MANDATE = json.loads((CONTRACTS_DIR / "examples" / "mandate.example.json").read_text("utf-8"))


@pytest.mark.parametrize("vector", VECTORS["vectors"], ids=lambda vector: vector["name"])
def test_matches_the_hand_written_vectors(vector):
    produced = canonical_bytes(vector["input"])
    assert produced == vector["canonical"].encode("utf-8")
    assert hashlib.sha256(produced).hexdigest() == vector["sha256"]


def test_key_order_in_the_input_does_not_matter():
    assert canonical_bytes({"b": 1, "a": [1, 2]}) == canonical_bytes({"a": [1, 2], "b": 1})


def test_list_order_does_matter():
    assert canonical_bytes([1, 2]) != canonical_bytes([2, 1])


@pytest.mark.parametrize(
    "value",
    [
        {"amount": 5000.5},  # decimal numbers print differently in different programs
        {"amount": 2**60},  # too large for every JSON reader to hold exactly
        {"₹": 1},  # keys must be plain ASCII
        {1: "x"},  # keys must be text
        {"tags": {"a", "b"}},  # sets aren't JSON
        {"raw": b"bytes"},  # neither are bytes
    ],
)
def test_refuses_values_that_could_sign_ambiguously(value):
    with pytest.raises((ValueError, TypeError)):
        canonical_bytes(value)


def test_error_says_where_the_problem_is():
    with pytest.raises(ValueError, match=r"\$\.limits\[1\]"):
        canonical_bytes({"limits": [100, 99.5]})


# --- What exactly a mandate signature covers -----------------------------------------------


def test_mandate_bytes_start_with_the_label():
    assert mandate_signing_bytes(MANDATE).startswith(MANDATE_LABEL)


def test_signature_field_is_not_part_of_what_is_signed():
    other_signature = dict(MANDATE, signature="B" * 86)
    assert mandate_signing_bytes(other_signature) == mandate_signing_bytes(MANDATE)


@pytest.mark.parametrize(
    "field, new_value",
    [
        ("max_amount_per_txn", 50000),  # the agent tries to raise its own limit
        ("allowed_payees", ["upi:attacker@okfake"]),  # ...or swap the payee
        ("expires_at", MANDATE["expires_at"] + 1),  # ...or stretch the expiry by 1 ms
    ],
)
def test_changing_any_signed_field_changes_the_bytes(field, new_value):
    tampered = dict(MANDATE, **{field: new_value})
    assert mandate_signing_bytes(tampered) != mandate_signing_bytes(MANDATE)


def test_example_mandate_bytes_never_change_silently():
    produced = hashlib.sha256(mandate_signing_bytes(MANDATE)).hexdigest()
    assert produced == VECTORS["mandate_example"]["signing_bytes_sha256"]
