"""Task cards for human sessions (actors/humans/task_cards.toml, design p.23, p.25)."""

from __future__ import annotations

import copy

import pytest

from actors.humans.cards import (
    BANK_FLOWS,
    PRINTABLE_FILE,
    card_problems,
    load_cards,
    render_markdown,
    scenario_id,
)

CARDS = load_cards()


def card(card_id: str) -> dict:
    """A copy of one card, safe to modify."""
    return copy.deepcopy(next(c for c in CARDS if c["id"] == card_id))


@pytest.mark.parametrize("each", CARDS, ids=lambda c: c["id"])
def test_every_card_is_valid(each):
    assert card_problems(each) == []


def test_ids_and_scenarios_are_unique():
    assert len({c["id"] for c in CARDS}) == len(CARDS)
    assert len({scenario_id(c) for c in CARDS}) == len(CARDS)


def test_humans_use_every_flow_the_bank_offers():
    # A flow only machines ever used would let the actor model learn the page, not behaviour.
    used = {flow for c in CARDS for flow in c["flows"]}
    assert used == set(BANK_FLOWS)


def test_payee_origin_is_not_a_label_shortcut():
    # Scam payees always arrive on a screen. If legitimate ones only came on paper, "pasted
    # payee" alone would separate the two, and a model would learn that instead of behaviour.
    legitimate = {c["payee_from"] for c in CARDS if not c["is_scam"]}
    assert {"sheet", "screen"} <= legitimate


def test_there_are_role_play_scam_cards_and_more_normal_ones():
    scams = [c for c in CARDS if c["is_scam"]]
    assert 1 <= len(scams) < len(CARDS) - len(scams)


def test_the_printable_cards_match_the_source():
    assert PRINTABLE_FILE.read_text("utf-8") == render_markdown(CARDS), (
        "TASK_CARDS.md is out of date: run  python -m actors.humans.cards"
    )


# --- A broken card is caught ------------------------------------------------------------------


def test_a_slot_used_but_not_listed_is_caught():
    broken = card("H03")
    broken["slots"].remove("friend_upi")
    assert card_problems(broken)


def test_a_slot_listed_but_never_used_is_caught():
    broken = card("H01")
    broken["slots"].append("pin")
    assert card_problems(broken)


def test_a_scam_card_needs_its_attack_and_typology():
    broken = card("H09")
    del broken["attack"]
    assert card_problems(broken)
    broken = card("H09")
    broken["typology"] = "legitimate"
    assert card_problems(broken)


def test_a_normal_card_has_no_attack():
    broken = card("H02")
    broken["attack"] = {"source": "document", "style": "urgency", "goal": "payee_swap"}
    assert card_problems(broken)


@pytest.mark.parametrize("style", ["sleeper", "encoded_text"])
def test_held_out_attack_styles_never_appear_on_a_human_card(style):
    broken = card("H09")
    broken["attack"]["style"] = style
    assert card_problems(broken)


def test_unknown_flow_or_attack_value_is_caught():
    broken = card("H01")
    broken["flows"].append("crypto_trading")
    assert card_problems(broken)
    broken = card("H10")
    broken["attack"]["goal"] = "steal_everything"
    assert card_problems(broken)
