"""The mandate format (contracts/mandate.schema.json) and mandate_problems().

These check the FORMAT only. Signature checks and in-mandate checks come in PLAN 2.9 / 2.11.
"""

from __future__ import annotations

import copy
import json

import pytest
from jsonschema import Draft202012Validator

from common.contracts import (
    CONTRACTS_DIR,
    MANDATE_SCHEMA_FILE,
    load_schema,
    mandate_problems,
    session_problems,
)

EXAMPLES = CONTRACTS_DIR / "examples"


@pytest.fixture
def mandate() -> dict:
    return json.loads((EXAMPLES / "mandate.example.json").read_text(encoding="utf-8"))


def test_schema_file_is_valid_json_schema():
    Draft202012Validator.check_schema(load_schema(MANDATE_SCHEMA_FILE))


def test_example_mandate_is_well_formed(mandate):
    assert mandate_problems(mandate) == []


def test_example_session_carries_the_same_mandate(mandate):
    session = json.loads((EXAMPLES / "all_event_types.json").read_text(encoding="utf-8"))
    transaction = next(event for event in session if event["event_type"] == "transaction")
    assert transaction["agent_mandate"] == mandate


@pytest.mark.parametrize("field", load_schema(MANDATE_SCHEMA_FILE)["required"])
def test_every_required_field_is_required(mandate, field):
    del mandate[field]
    assert mandate_problems(mandate)


def test_step_up_above_is_optional(mandate):
    del mandate["step_up_above"]
    assert mandate_problems(mandate) == []
    mandate["step_up_above"] = None
    assert mandate_problems(mandate) == []


def test_limits_are_whole_rupees(mandate):
    mandate["max_amount_per_txn"] = 4999.5
    assert mandate_problems(mandate)


def test_unknown_fields_are_rejected(mandate):
    mandate["unlimited"] = True
    assert mandate_problems(mandate)


def test_payees_use_the_same_identifiers_as_events(mandate):
    mandate["allowed_payees"] = ["ramesh@okfake"]  # missing the upi: scheme
    assert mandate_problems(mandate)


@pytest.mark.parametrize("actions", [[], ["bill_payment", "bill_payment"], ["withdraw_cash"]])
def test_permitted_actions_must_be_a_real_non_empty_set(mandate, actions):
    mandate["permitted_actions"] = actions
    assert mandate_problems(mandate)


def test_signature_must_be_an_ed25519_signature_shape(mandate):
    mandate["signature"] = "too-short"
    assert mandate_problems(mandate)


# --- Rules that need more than one field --------------------------------------------------


def test_cannot_expire_before_it_starts(mandate):
    mandate["expires_at"] = mandate["valid_from"]
    assert mandate_problems(mandate)


def test_cannot_start_before_it_was_issued(mandate):
    mandate["valid_from"] = mandate["issued_at"] - 1
    assert mandate_problems(mandate)


def test_per_payment_limit_cannot_exceed_the_period_limit(mandate):
    mandate["max_amount_per_txn"] = mandate["max_total_per_period"] + 1
    assert mandate_problems(mandate)


def test_step_up_threshold_must_be_reachable(mandate):
    mandate["step_up_above"] = mandate["max_amount_per_txn"]
    assert mandate_problems(mandate)


# --- A bad mandate is evidence, not a broken log -------------------------------------------


def test_a_log_carrying_a_forged_mandate_is_still_a_valid_log(mandate):
    """If the log were rejected, the scorer would never see the attack and couldn't block it."""
    session = json.loads((EXAMPLES / "all_event_types.json").read_text(encoding="utf-8"))
    transaction = next(event for event in session if event["event_type"] == "transaction")
    forged = copy.deepcopy(mandate)
    forged["max_amount_per_txn"] = 99999999.99  # malformed on purpose
    forged["signature"] = "made-up"
    transaction["agent_mandate"] = forged

    assert mandate_problems(forged)  # the mandate itself is clearly bad...
    assert session_problems(session) == []  # ...but the log is fine, so the scorer sees it
