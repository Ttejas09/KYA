"""Session labels: the answer key (contracts/label.schema.json, design p.26)."""

from __future__ import annotations

import copy
import json

import pytest
from jsonschema import Draft202012Validator

from common.contracts import (
    AGENT_READING_MODES,
    BOT_FRAMEWORKS,
    CONTRACTS_DIR,
    LABEL_SCHEMA_FILE,
    label_problems,
    load_schema,
)

EXAMPLES = json.loads((CONTRACTS_DIR / "examples" / "labels.example.json").read_text("utf-8"))


def example(session_id: str) -> dict:
    """A copy of one example label, safe to modify."""
    return copy.deepcopy(next(label for label in EXAMPLES if label["session_id"] == session_id))


LEGIT_AGENT = "S-000001"  # browser-use agent paying a bill inside its mandate
SCAM_VICTIM = "S-000002"  # human tricked by a fake support chat
STUFFING_BOT = "S-000003"  # plain-HTTP credential stuffing
MIXED = "S-000004"  # a human logs in, then an injected agent takes over
RESISTED = "S-000005"  # an agent that saw an injection and ignored it


def test_schema_file_is_valid_json_schema():
    Draft202012Validator.check_schema(load_schema(LABEL_SCHEMA_FILE))


@pytest.mark.parametrize("label", EXAMPLES, ids=lambda label: label["session_id"])
def test_every_example_label_is_valid(label):
    assert label_problems(label) == []


def test_examples_cover_every_actor_class_and_a_mixed_session():
    assert {label["actor_class"] for label in EXAMPLES} == {"human", "scripted_bot", "llm_agent"}
    assert any(len(label["segments"]) > 1 for label in EXAMPLES)


def test_python_framework_lists_match_the_schema():
    in_schema = set(load_schema(LABEL_SCHEMA_FILE)["$defs"]["framework"]["enum"])
    assert in_schema == BOT_FRAMEWORKS | set(AGENT_READING_MODES)


# --- Outcome is judged by the customer's intent --------------------------------------------


def test_a_legitimate_session_cannot_be_fraud():
    label = example(LEGIT_AGENT)
    label["is_fraud"] = True
    assert label_problems(label)


def test_an_attack_needs_its_typology():
    label = example(LEGIT_AGENT)
    label["attack"] = {"source": "document", "style": "urgency", "goal": "payee_swap"}
    assert label_problems(label)


def test_a_resisted_attack_is_not_fraud_but_keeps_its_typology():
    label = example(RESISTED)
    assert label["attack"] is not None and label["is_fraud"] is False
    assert label_problems(label) == []


# --- Actor fields must fit the actor ----------------------------------------------------------


def test_human_sessions_need_a_person_and_no_framework():
    label = example(SCAM_VICTIM)
    label["person_id"] = None
    assert label_problems(label)
    label = example(SCAM_VICTIM)
    label["framework"] = "selenium"
    assert label_problems(label)


# --- The fairness slice needs every human's setup (design p.14, p.27) -------------------------


@pytest.mark.parametrize("session_id", [SCAM_VICTIM, MIXED])
def test_a_session_with_a_human_needs_its_setup(session_id):
    label = example(session_id)
    label["human_setup"] = None
    assert label_problems(label)


def test_a_session_without_a_human_has_no_setup():
    label = example(STUFFING_BOT)
    label["human_setup"] = {"device": "desktop", "assistive_tech": [], "password_manager": False}
    assert label_problems(label)


def test_a_volunteer_may_choose_not_to_say():
    # null means "not shared", which is kept apart from [] ("none"): unknown is never none.
    label = example(SCAM_VICTIM)
    label["human_setup"] = {"device": "mobile", "assistive_tech": None, "password_manager": None}
    assert label_problems(label) == []


@pytest.mark.parametrize(
    "assistive_tech",
    [["screen_reader", "screen_reader"], ["mind_reader"], "screen_reader"],
)
def test_assistive_tech_is_a_list_of_known_tools_without_repeats(assistive_tech):
    label = example(SCAM_VICTIM)
    label["human_setup"]["assistive_tech"] = assistive_tech
    assert label_problems(label)


def test_device_is_desktop_or_mobile():
    label = example(SCAM_VICTIM)
    label["human_setup"]["device"] = "smart_fridge"
    assert label_problems(label)


@pytest.mark.parametrize(
    "field, value",
    [("model", "qwen3:8b"), ("framework", "browser-use"), ("mimicry_level", None)],
)
def test_bot_fields_must_fit_a_bot(field, value):
    label = example(STUFFING_BOT)
    label[field] = value
    assert label_problems(label)


def test_agent_reading_mode_follows_from_its_framework():
    label = example(LEGIT_AGENT)
    label["reading_mode"] = "screenshots"  # browser-use reads page code
    assert label_problems(label)


def test_agent_needs_its_model():
    label = example(LEGIT_AGENT)
    label["model"] = None
    assert label_problems(label)


# --- Mixed sessions (design p.6) ------------------------------------------------------------


def test_a_non_human_segment_makes_the_session_non_human():
    label = example(MIXED)
    label["actor_class"] = "human"
    assert label_problems(label)


def test_segments_are_in_time_order():
    label = example(MIXED)
    label["segments"].reverse()
    assert label_problems(label)


# --- Data provenance ----------------------------------------------------------------------


def test_generated_sessions_are_for_training_only():
    label = example(LEGIT_AGENT)
    label["origin"] = "fitted_generator"
    label["split"] = "test"
    assert label_problems(label)
    label["split"] = "train"
    assert label_problems(label) == []


def test_unknown_attack_style_is_rejected():
    label = example(RESISTED)
    label["attack"]["style"] = "telepathy"
    assert label_problems(label)
