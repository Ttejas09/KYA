"""The mock bank's seed (contracts/bank_seed.schema.json, PLAN 2.1).

The orchestrator writes a seed for every run and the bank reads it, so the format is the
interface between simulation/ and bank/, which may not import each other.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from common.contracts import (
    BANK_SEED_SCHEMA_FILE,
    CONTRACTS_DIR,
    bank_seed_problems,
    load_schema,
)

EXAMPLE = CONTRACTS_DIR / "examples" / "bank_seed.example.json"
DEMO_SEED = Path(__file__).resolve().parents[2] / "bank" / "app" / "seed.json"


@pytest.fixture
def seed() -> dict:
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


def test_the_schema_is_a_valid_json_schema():
    Draft202012Validator.check_schema(load_schema(BANK_SEED_SCHEMA_FILE))


def test_the_example_and_the_bank_demo_seed_are_valid(seed):
    assert bank_seed_problems(seed) == []
    assert bank_seed_problems(json.loads(DEMO_SEED.read_text(encoding="utf-8"))) == []


def test_unknown_fields_are_refused(seed):
    seed["customers"][0]["is_fraud"] = True  # nothing like a label can ride along
    assert bank_seed_problems(seed)


def test_a_customer_id_or_username_is_used_once(seed):
    twin = copy.deepcopy(seed["customers"][0])
    seed["customers"].append(twin)
    problems = bank_seed_problems(seed)
    assert any("customer_id used more than once" in p for p in problems)
    assert any("username used more than once" in p for p in problems)


@pytest.mark.parametrize(
    "field", ["payees_by_customer", "paid_payees_by_customer", "requests_by_customer"]
)
def test_per_customer_lists_name_a_known_customer(seed, field):
    seed.setdefault(field, {})["C9999"] = []
    assert any("no such customer" in p for p in bank_seed_problems(seed))


def test_a_request_belongs_to_the_customer_it_is_filed_under(seed):
    seed["requests_by_customer"]["C1001"] = [
        {
            "request_id": "req_1",
            "customer_id": "C1002",
            "from_name": "Aditi Kamath",
            "from_payee_id": "upi:aditi.kamath466@ybfake",
            "rail": "upi",
            "amount_inr": 450.0,
            "note": "Dinner",
            "status": "pending",
        }
    ]
    assert any("names another customer" in p for p in bank_seed_problems(seed))


def test_one_bill_per_biller_and_consumer_number(seed):
    seed["bills"].append(copy.deepcopy(seed["bills"][0]) | {"bill_id": "BILL-2"})
    assert any("two bills" in p for p in bank_seed_problems(seed))


def test_the_clock_may_be_simulated_or_real(seed):
    seed["clock_start_ms"] = None
    assert bank_seed_problems(seed) == []
    seed["clock_start_ms"] = -1
    assert bank_seed_problems(seed)


@pytest.mark.parametrize("bad", [float("nan"), float("inf")])
def test_money_must_be_a_finite_number(seed, bad):
    seed["customers"][0]["balance_inr"] = bad
    assert bank_seed_problems(seed)
