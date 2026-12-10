"""The event contract (contracts/event.*.schema.json) and its validator.

Each test is one rule the contract enforces. Several are privacy or no-leakage guarantees
that hold *by construction*: a log that breaks them is rejected before anyone can use it.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from common.contracts import (
    CONTRACTS_DIR,
    SCHEMA_FILES,
    event_problems,
    event_types,
    load_schema,
    read_log,
    session_problems,
    to_base,
)

EXAMPLE = CONTRACTS_DIR / "examples" / "all_event_types.json"


@pytest.fixture
def session() -> list[dict]:
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


def first(session: list[dict], event_type: str) -> dict:
    """A copy of the first event of a given type, safe to modify."""
    return copy.deepcopy(next(event for event in session if event["event_type"] == event_type))


# --- The schema files themselves -----------------------------------------------------------


@pytest.mark.parametrize("filename", sorted(SCHEMA_FILES.values()))
def test_schema_files_are_valid_json_schema(filename):
    Draft202012Validator.check_schema(load_schema(filename))  # raises if the schema is malformed


# --- The example and the two tiers ---------------------------------------------------------


def test_example_uses_every_event_type_once(session):
    types = [event["event_type"] for event in session]
    assert sorted(types) == sorted(event_types("extended"))


def test_example_session_is_valid(session):
    assert session_problems(session) == []


def test_base_types_are_a_subset_of_extended_types():
    assert event_types("base") < event_types("extended")


def test_stripped_log_passes_the_strict_base_schema(session):
    base = to_base(session)
    assert {event["event_type"] for event in base} <= event_types("base")
    assert session_problems(base, tier="base") == []


def test_base_schema_rejects_our_extensions(session):
    assert event_problems(first(session, "mouse_move"), tier="base")
    click = first(session, "click")
    assert event_problems(click, tier="base")  # carries click coordinates, an extension


# --- Privacy and no-leakage, enforced by the contract ------------------------------------


def test_a_keystroke_can_never_carry_the_key(session):
    keystroke = first(session, "keystroke")
    keystroke["keystroke"]["key"] = "a"
    assert event_problems(keystroke)


def test_labels_can_never_ride_inside_a_log(session):
    event = first(session, "page_view")
    event["label"] = {"actor_class": "human", "is_fraud": False}
    assert event_problems(event)


def test_unknown_fields_are_rejected(session):
    event = first(session, "click")
    event["anything_new"] = 1
    assert event_problems(event)


# --- Details must match their event type -------------------------------------------------


def test_transaction_event_must_carry_the_payment(session):
    transaction = first(session, "transaction")
    del transaction["transaction"]
    assert event_problems(transaction)


def test_payment_details_only_on_transaction_events(session):
    click = first(session, "click")
    click["transaction"] = first(session, "transaction")["transaction"]
    assert event_problems(click)


def test_mandate_only_on_transaction_events(session):
    page_view = first(session, "page_view")
    page_view["agent_mandate"] = {"mandate_id": "M-0001"}
    assert event_problems(page_view)


def test_details_object_must_match_the_event_type(session):
    click = first(session, "click")
    click["keystroke"] = {"dwell_ms": 80}
    assert event_problems(click)


def test_extended_event_must_carry_its_details(session):
    scroll = first(session, "scroll")
    del scroll["scroll"]
    assert event_problems(scroll)


@pytest.mark.parametrize("payee_id", ["ramesh@okfake", "upi:", "upi:has space", "iban:123"])
def test_payee_id_needs_a_known_scheme(session, payee_id):
    transaction = first(session, "transaction")
    transaction["transaction"]["payee_id"] = payee_id
    assert event_problems(transaction)


def test_failed_signature_must_say_why(session):
    identity = first(session, "agent_identity")
    identity["agent_identity"]["signature"] = "failed"
    assert event_problems(identity)  # failure_reason is still null
    identity["agent_identity"]["failure_reason"] = "replayed_nonce"
    assert event_problems(identity) == []


def test_reply_citing_an_event_must_name_it(session):
    reply = first(session, "agent_reply")
    reply["agent_reply"].update(claimed_source="session_event", cited_event_id=None)
    assert event_problems(reply)
    reply["agent_reply"]["cited_event_id"] = "e012"
    assert event_problems(reply) == []


# --- Whole-session rules ------------------------------------------------------------------


def test_empty_log_is_rejected():
    assert session_problems([])


def test_one_log_holds_one_session(session):
    session[3]["session_id"] = "S-999999"
    assert session_problems(session)


def test_event_ids_are_unique(session):
    session[3]["event_id"] = session[2]["event_id"]
    assert session_problems(session)


def test_events_are_in_time_order(session):
    session[3]["timestamp_ms"] = session[2]["timestamp_ms"] - 1
    assert session_problems(session)


# --- Payment outcomes (written after the decision; never read by the scorer) -------------------


def test_outcome_must_point_to_an_earlier_transaction(session):
    outcome = next(event for event in session if event["event_type"] == "payment_outcome")
    outcome["payment_outcome"]["transaction_event_id"] = "e999"
    assert session_problems(session)


def test_outcome_cannot_come_before_its_transaction(session):
    outcome = session.pop()  # the outcome is the last event in the example
    outcome["timestamp_ms"] = session[0]["timestamp_ms"]
    session.insert(1, outcome)
    session[1]["timestamp_ms"] = session[0]["timestamp_ms"]
    assert any("must follow its transaction" in problem for problem in session_problems(session))


@pytest.mark.parametrize(
    "decided_action, status",
    [("allow", "pending"), ("block", "executed"), ("block", "pending"), ("step_up", "pending")],
)
def test_outcome_must_fit_the_decision(session, decided_action, status):
    outcome = first(session, "payment_outcome")
    outcome["payment_outcome"].update(decided_action=decided_action, status=status)
    assert event_problems(outcome)


def test_an_allowed_payment_the_rails_refuse_is_declined(session):
    # Contract 1.10.1: allow executes unless the rails refuse it (too little balance, say).
    outcome = first(session, "payment_outcome")
    outcome["payment_outcome"].update(decided_action="allow", status="declined")
    assert event_problems(outcome) == []


@pytest.mark.parametrize(
    "bad_value", [float("nan"), float("inf"), float("-inf"), "half a pair \ud800"]
)
def test_an_event_must_be_strict_json(session, bad_value):
    # Python's json module reads these, and the schema can't see them, but they can't be
    # written back as strict JSON: a log holding one couldn't be sent to the scorer.
    click = first(session, "click")
    click["element_id" if isinstance(bad_value, str) else "timestamp_ms"] = bad_value
    assert any("not strict JSON" in problem for problem in event_problems(click))


def test_a_hold_may_still_be_pending_when_the_session_ends(session):
    outcome = first(session, "payment_outcome")
    outcome["payment_outcome"].update(decided_action="hold", status="pending")
    assert event_problems(outcome) == []


def test_one_customer_per_session(session):
    session[1]["principal_id"] = "C9999"
    assert session_problems(session)


# --- Reading files --------------------------------------------------------------------------


def test_reads_json_and_jsonl(tmp_path: Path, session):
    as_json = tmp_path / "s.json"
    as_json.write_text(json.dumps(session), encoding="utf-8")
    as_jsonl = tmp_path / "s.jsonl"
    as_jsonl.write_text("\n".join(json.dumps(event) for event in session), encoding="utf-8")
    assert read_log(as_json) == read_log(as_jsonl) == session


def test_jsonl_splits_on_line_feeds_only(tmp_path: Path, session):
    # U+2028 (line separator) may sit raw inside a JSON string; str.splitlines() would cut
    # the event in two there (found by the 1.11 review).
    note = first(session, "content_view")
    note["content_view"]["text"] = "first line\u2028second line"
    path = tmp_path / "s.jsonl"
    path.write_text(json.dumps(note, ensure_ascii=False) + "\n", encoding="utf-8")
    assert read_log(path) == [note]
