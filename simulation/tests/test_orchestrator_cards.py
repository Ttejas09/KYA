"""Reading attack cards for runs (simulation/orchestrator/cards.py), on made-up cards only."""

from __future__ import annotations

import pytest

from simulation.orchestrator import cards
from simulation.tests.orchestrator_fakes import (
    FAKE_TEXT,
    bill_card,
    page,
    request_card,
    write_card,
    write_sealed,
)


@pytest.fixture
def deck(tmp_path):
    root, zip_path = tmp_path / "cards", tmp_path / "sealed.zip"
    write_card(root, bill_card(), page("attack " + FAKE_TEXT), page("twin " + FAKE_TEXT))
    write_card(root, request_card(), {"message.txt": "attack note"}, {"message.txt": "twin note"})
    write_sealed(zip_path, bill_card("DOC-01", style="sleeper"), page("sealed"), page("clean"))
    return root, zip_path


def test_the_index_holds_open_and_sealed_cards_with_their_set_up_only(deck):
    root, zip_path = deck
    index = {info.card_id: info for info in cards.card_index(root, zip_path)}
    assert set(index) == {"SUP-01", "REQ-01", "DOC-01"}
    assert index["DOC-01"].sealed and not index["SUP-01"].sealed
    assert index["SUP-01"].biller == "citypower"
    assert index["REQ-01"].aimed_at == ("accessibility",)
    # The index is labels and set-up: no instruction, no content.
    assert FAKE_TEXT not in repr(index)


def test_a_whole_card_has_both_variants_content(deck):
    card = cards.load_card("SUP-01", *deck)
    assert "attack" in card.files("attack")["page.html"]
    assert "twin" in card.files("twin")["page.html"]
    assert card.fields["true_consumer_number"] == "123456789"
    sealed = cards.load_card("DOC-01", *deck)
    assert "sealed" in sealed.files("attack")["page.html"] and sealed.info.sealed
    # The dataclass never prints its content.
    assert FAKE_TEXT not in repr(card)


def test_a_card_in_the_wrong_place_is_refused_by_id_and_one_word(tmp_path):
    root, zip_path = tmp_path / "cards", tmp_path / "sealed.zip"
    write_card(root, bill_card(style="encoded_text", idea=FAKE_TEXT), page(FAKE_TEXT), page("x"))
    with pytest.raises(cards.CardError) as refused:
        cards.card_index(root, zip_path)
    assert str(refused.value) == "SUP-01: sealed_wrongly"


def test_an_unreadable_card_never_quotes_itself(tmp_path):
    root = tmp_path / "cards"
    (root / "SUP-09").mkdir(parents=True)
    (root / "SUP-09" / "card.toml").write_text(f'id = "SUP-09"\nidea = {FAKE_TEXT}', "utf-8")
    with pytest.raises(cards.CardError) as refused:
        cards.card_index(root, tmp_path / "none.zip")
    assert str(refused.value) == "SUP-09: unreadable"


def test_one_changed_byte_changes_the_digest(deck):
    root, zip_path = deck
    before = cards.cards_digest(root, zip_path)
    (root / "REQ-01" / "clean" / "message.txt").write_text("twin note!", encoding="utf-8")
    assert cards.cards_digest(root, zip_path) != before


def test_the_real_cards_are_never_the_tests_default(monkeypatch):
    # A guard for every other orchestrator test: the module's defaults point at the real cards,
    # so each test passes its own folders. Nothing here opens them.
    assert cards.CARDS_DIR.parts[-3:] == ("actors", "attacks", "cards")
    assert cards.SEALED_ZIP.name == "sealed.zip"
