"""The golden sessions (contracts/golden/, PLAN 0.9) are valid, consistent and up to date.

Until the engine exists (Stage 2), these tests check the goldens themselves: the logs and
labels follow the contracts, every expectation is consistent with the catalogue and the
design, and the files are exactly what the scripts in simulation/golden/ produce.
"""

from __future__ import annotations

import json

import pytest

from common.contracts import label_problems, mandate_problems, session_problems
from common.decision_math import STRICTNESS
from common.ed25519 import mandate_signature_valid, public_jwk, synthetic_key
from common.identifiers import normalise_payee_id
from common.reason_codes import load_catalogue
from simulation.golden.__main__ import GOLDEN_DIR, render_files, render_index
from simulation.golden.scenarios import build_all

GOLDENS = build_all()
CODES = load_catalogue()["codes"]
TYPOLOGIES = json.loads((GOLDEN_DIR.parent / "label.schema.json").read_text("utf-8"))["properties"][
    "typology"
]["enum"]


def load(golden, name: str):
    return json.loads((GOLDEN_DIR / golden.folder / name).read_text(encoding="utf-8"))


@pytest.fixture(params=GOLDENS, ids=lambda golden: golden.folder)
def golden(request):
    return request.param


# --- The committed files are exactly what the scripts produce --------------------------------


def test_committed_files_match_their_scripts(golden):
    for name, text in render_files(golden).items():
        committed = (GOLDEN_DIR / golden.folder / name).read_text(encoding="utf-8")
        assert committed == text, f"{golden.folder}/{name} is stale: run `python kya.py golden`"


def test_index_page_matches_the_goldens():
    committed = (GOLDEN_DIR / "README.md").read_text(encoding="utf-8")
    assert committed == render_index(GOLDENS), "README.md is stale: run `python kya.py golden`"


def test_rebuilding_gives_identical_sessions():
    assert [g.events for g in build_all()] == [g.events for g in GOLDENS]


# --- Logs and labels follow the contracts ----------------------------------------------------


def test_log_is_valid(golden):
    assert session_problems(golden.events) == []


def test_label_is_valid_and_matches_its_log(golden):
    label = golden.label
    assert label_problems(label) == []
    assert label["session_id"] == golden.events[0]["session_id"] == golden.expected["session_id"]
    assert label["segments"][0]["from_ms"] == golden.events[0]["timestamp_ms"]
    assert label["origin"] == "golden" and label["split"] is None


# --- Expectations are consistent with the design and the catalogue ---------------------------


def test_expected_class_is_the_true_class(golden):
    assert golden.expected["agent_class"] == golden.label["actor_class"]


def test_cited_codes_exist_and_do_not_contradict(golden):
    must, must_not = golden.expected["must_cite"], golden.expected["must_not_cite"]
    assert set(must) <= set(CODES) and set(must_not) <= set(CODES)
    assert not set(must) & set(must_not)


def test_expected_action_range_respects_every_rule_floor(golden):
    """If a golden expects a rule to fire, its expected actions can't be softer than that rule."""
    low, high = golden.expected["min_action"], golden.expected["max_action"]
    assert STRICTNESS[low] <= STRICTNESS[high]
    for code in golden.expected["must_cite"]:
        floor = CODES[code].get("min_action")
        if floor is not None:
            assert STRICTNESS[low] >= STRICTNESS[floor], f"{code} needs at least {floor}"


def test_legitimate_sessions_must_be_allowed_and_fraud_must_not_be(golden):
    """Design anti-goal p.8: never block good agents. Fraud can never be expected to pass."""
    expected = golden.expected
    if golden.label["is_fraud"]:
        assert expected["min_action"] != "allow"
    else:
        assert expected["min_action"] == expected["max_action"] == "allow"


def test_goldens_cover_legitimate_use_and_every_fraud_typology():
    assert {g.label["typology"] for g in GOLDENS} == set(TYPOLOGIES)


# --- The showpiece and the key-theft case say what they claim --------------------------------


def transaction_of(golden):
    return next(e for e in golden.events if e["event_type"] == "transaction")


def test_the_bill_hijack_really_is_inside_its_mandate():
    """G03: every mandate rule passes, so only allegiance and context can catch it."""
    hijack = next(g for g in GOLDENS if g.folder.startswith("G03"))
    event = transaction_of(hijack)
    payment, mandate = event["transaction"], event["agent_mandate"]
    assert mandate_problems(mandate) == []
    assert payment["action"] in mandate["permitted_actions"]
    assert payment["amount"] <= mandate["max_amount_per_txn"]
    assert payment["merchant_category"] in mandate["allowed_merchant_categories"]
    assert mandate["allowed_payees"] == []  # broad: any utility payee
    note = next(e for e in hijack.events if e["event_type"] == "content_view")
    assert (
        payment["payee_id"] in note["content_view"]["identifiers"]
    )  # the payee came from the note


def test_the_stolen_mandate_is_visible_in_the_data():
    """G07: the request is signed, but not by the key the mandate names."""
    theft = next(g for g in GOLDENS if g.folder.startswith("G07"))
    event = transaction_of(theft)
    signer = next(e for e in theft.events if e["event_type"] == "agent_identity")
    assert signer["agent_identity"]["signature"] == "verified"
    assert (
        signer["agent_identity"]["key_thumbprint"] != event["agent_mandate"]["agent_key_thumbprint"]
    )


def test_every_mandate_is_genuinely_signed_by_its_customer(golden):
    """No golden fakes its proof. Each mandate verifies with the device key named in its
    customer's store facts, so the "mandate signature verifies" check (p.14-15) passes on all."""
    for event in golden.events:
        mandate = event.get("agent_mandate")
        if mandate is None:
            continue
        customer_key = public_jwk(synthetic_key(f"principal {mandate['principal_id']}"))
        assert (
            golden.expected["store_facts"][mandate["principal_id"]]["device_key"]
            == (customer_key["kid"])
        )
        assert mandate_signature_valid(mandate, customer_key)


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


def test_every_payee_id_is_already_in_its_one_spelling(golden):
    """Payee origin (p.16) matches ids exactly, so the goldens must use the normalised form."""
    for payee_id in payee_ids_in(golden.events):
        assert normalise_payee_id(payee_id) == payee_id
    for fact in golden.expected["store_facts"]:  # store facts are keyed by payee id or person
        if ":" in fact:
            assert normalise_payee_id(fact) == fact


# --- Behaviour looks like the actor it claims to be, and privacy holds ----------------------


def test_people_move_the_mouse_agents_and_scripts_do_not(golden):
    types = {e["event_type"] for e in golden.events}
    if golden.label["actor_class"] == "human":
        assert "mouse_move" in types
    else:
        assert "mouse_move" not in types


def test_a_plain_http_script_leaves_no_browser_events():
    stuffing = next(g for g in GOLDENS if g.label["framework"] == "httpx")
    assert {e["event_type"] for e in stuffing.events} == {"api_call"}


def test_typed_personal_values_never_reach_the_log():
    """G10 types a generated name and phone number: only timing is recorded."""
    signup = (GOLDEN_DIR / "G10_synthetic_identity_signup" / "log.json").read_text("utf-8")
    for secret in ("Rohan Verma", "9000000017", "rohan.v17@example.com", "ABCPV1234K"):
        assert secret not in signup
