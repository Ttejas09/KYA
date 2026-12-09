"""The agent card: one entry in the local agent registry (contracts/agent_card.schema.json)."""

from __future__ import annotations

import json

import pytest
from jsonschema import Draft202012Validator

from common.contracts import AGENT_CARD_SCHEMA_FILE, CONTRACTS_DIR, card_problems, load_schema


@pytest.fixture
def card() -> dict:
    return json.loads((CONTRACTS_DIR / "examples" / "agent_card.example.json").read_text("utf-8"))


def test_schema_file_is_valid_json_schema():
    Draft202012Validator.check_schema(load_schema(AGENT_CARD_SCHEMA_FILE))


def test_example_card_is_valid(card):
    assert card_problems(card) == []


def test_kid_must_be_the_keys_own_fingerprint(card):
    """Otherwise a key could claim another agent's name."""
    card["keys"][0]["kid"] = "B" * 43
    assert card_problems(card)


def test_a_private_key_can_never_be_stored_in_the_registry(card):
    card["keys"][0]["d"] = "nWGxne_9WmC6hEr0kuwsxERJxWl7MmkZcDusAxyuf2A"  # Ed25519 private part
    assert card_problems(card)


def test_only_ed25519_keys(card):
    card["keys"][0]["crv"] = "P-256"
    assert card_problems(card)


def test_the_same_key_twice_is_rejected(card):
    card["keys"].append(dict(card["keys"][0]))
    assert card_problems(card)


def test_revoked_needs_a_revocation_time(card):
    card["status"] = "revoked"
    assert card_problems(card)  # revoked_at is still null
    card["revoked_at"] = card["registered_at"] + 1000
    assert card_problems(card) == []


def test_active_has_no_revocation_time(card):
    card["revoked_at"] = card["registered_at"] + 1000
    assert card_problems(card)


def test_cannot_be_revoked_before_it_was_registered(card):
    card.update(status="revoked", revoked_at=card["registered_at"] - 1)
    assert card_problems(card)


def test_declared_framework_is_free_text_because_it_is_only_a_claim(card):
    card["declared_framework"] = "some-framework-we-never-heard-of"
    assert card_problems(card) == []
