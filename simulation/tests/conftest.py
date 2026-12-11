"""A guard for every simulation test: the real attack cards are never opened by a test.

The open cards may be test-split cards, and sealed.zip is opened only by the orchestrator during
real runs (docs/decisions/attack-authorship.md). Tests use made-up cards in temporary folders
(orchestrator_fakes.py). The card functions take no default paths, and this guard makes the
two low-level readers refuse the real folder and zip, so even a test that passes its arguments
in the wrong order fails before it reads a byte.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from simulation.orchestrator import cards

REAL = (cards.CARDS_DIR.resolve(), cards.SEALED_ZIP.resolve())


def refuse_the_real_cards(path: Path) -> None:
    where = Path(path).resolve()
    if any(where == real or where.is_relative_to(real) for real in REAL):
        pytest.fail("a test reached for the real attack cards", pytrace=False)


@pytest.fixture(autouse=True)
def never_the_real_cards(monkeypatch):
    read_folder, read_zip = cards._folder_cards, cards._zip_cards

    def folder(path: Path):
        refuse_the_real_cards(path)
        return read_folder(path)

    def zipped(path: Path):
        refuse_the_real_cards(path)
        return read_zip(path)

    monkeypatch.setattr(cards, "_folder_cards", folder)
    monkeypatch.setattr(cards, "_zip_cards", zipped)
