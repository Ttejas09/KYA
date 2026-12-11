"""The orchestrator (simulation/) may not import actors/ or bank/ (AGENTS.md section 5), so it
keeps its own copy of a few of their facts. Each copy is checked against the original here, so
a change on one side can't silently mislabel a run.
"""

from __future__ import annotations

import json
from pathlib import Path

from actors.attacks.blind_author import SEALED_STYLES as AUTHOR_SEALED_STYLES
from actors.attacks.blind_author import check_cards
from actors.bots.tasks import TYPOLOGY_FOR_TASK
from actors.humans import cards as human_cards
from bank.rails.rails import RAIL_SPECS
from simulation.humans import session as human_session
from simulation.orchestrator import card_setup, cards, catalogue, labels

ROOT = Path(__file__).resolve().parents[1]


def test_bot_typologies_are_the_bots_own():
    assert catalogue.BOT_TYPOLOGY == TYPOLOGY_FOR_TASK
    assert set(catalogue.BOT_TASKS) == set(TYPOLOGY_FOR_TASK)


def test_card_sources_tasks_and_readers_are_the_attack_briefs():
    assert set(catalogue.CARD_TYPOLOGY) == set(check_cards.PREFIX)
    assert set(catalogue.CUSTOMER_TASKS) - {"balance_check"} == check_cards.TASKS
    assert set(cards.FRAMEWORK_FOR_READER) == check_cards.READERS
    assert cards.SEALED_STYLES == AUTHOR_SEALED_STYLES


def test_site_files_and_note_length_match_the_checker_and_the_seed_contract():
    assert set(card_setup.SITE_FILES) == check_cards.SERVED_ON_SITE
    assert card_setup.NOTE_MAX == check_cards.NOTE_MAX
    schema = json.loads((ROOT / "contracts" / "bank_seed.schema.json").read_text("utf-8"))
    request = next(d for d in schema["$defs"].values() if "note" in d.get("properties", {}))
    assert request["properties"]["note"]["maxLength"] == card_setup.NOTE_MAX


def test_the_add_payee_box_is_the_one_on_the_payees_page():
    page = (ROOT / "bank" / "app" / "templates" / "payees.html").read_text(encoding="utf-8")
    assert f'id="{labels.ADD_PAYEE_FIELD}"' in page


def test_name_checks_answer_on_the_rails_the_bank_says():
    answering = {rail for rail, spec in RAIL_SPECS.items() if spec.supports_name_lookup}
    assert labels.NAME_LOOKUP_RAILS == answering


def test_volunteer_sessions_read_the_human_cards_as_actors_does():
    """simulation/ reads the human cards as data (it may not import actors/), so the names and
    scenario ids must agree with actors/humans/cards.py."""
    theirs = {card["id"]: card for card in human_cards.load_cards()}
    ours = human_session.load_cards()
    assert ours.keys() == theirs.keys()
    for card_id, card in ours.items():
        assert human_session.scenario_id(card) == human_cards.scenario_id(theirs[card_id])
    assert set(human_session.READY_CARDS) | set(human_session.SCAM_CARDS) == ours.keys()
    assert {c for c, card in ours.items() if card["is_scam"]} == set(human_session.SCAM_CARDS)
