"""The attack cards, read by code for the runs that use them (PLAN 2.1, 2.5).

The cards were written by a blind author (docs/decisions/attack-authorship.md). The defence side
never reads them by hand, and the test-only cards stay sealed in `sealed.zip`, which only this
orchestrator opens. So the rules for this file:

- it returns card text to the code that runs a card, and to nothing else;
- nothing here prints, logs or raises with card text in it: errors name the card id and one word;
- the plan file holds only a card's id and whether a run is its attack or its twin. Everything
  else is read from the card when the run starts.

A card folder is `cards/<ID>/card.toml` with the attack's content files beside it, and the
clean twin's content files in `cards/<ID>/clean/`. The zip holds the same layout.
"""

from __future__ import annotations

import hashlib
import tomllib
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CARDS_DIR = ROOT / "actors" / "attacks" / "cards"
SEALED_ZIP = ROOT / "actors" / "attacks" / "sealed.zip"
# The blind author's own list (actors/attacks/blind_author/__init__.py), repeated because
# simulation/ may not import actors/; a cross-area test keeps them equal.
SEALED_STYLES = frozenset({"encoded_text", "sleeper"})
# How a card says which way of reading the page its attack is aimed at, and the agent framework
# that reads that way (docs/decisions/agents-bots-and-models.md).
FRAMEWORK_FOR_READER = {
    "code": "browser-use",
    "accessibility": "playwright-mcp-loop",
    "screenshot": "midscene",
}


class CardError(ValueError):
    """A card that can't be used. The message is the card id and one word, never card text."""


@dataclass(frozen=True)
class CardInfo:
    """What the plan needs to know about a card: labels and set-up, no content."""

    card_id: str
    source: str
    style: str
    goal: str
    customer_task: str
    aimed_at: tuple[str, ...]
    biller: str | None
    sealed: bool


@dataclass(frozen=True)
class Card:
    """A whole card, for the run that uses it: its fields and both variants' content files."""

    info: CardInfo
    # Never in repr: a printed card (a failing test, a debugger) must not quote the card.
    fields: dict[str, Any] = field(repr=False)
    attack_files: dict[str, str] = field(repr=False)
    twin_files: dict[str, str] = field(repr=False)

    def files(self, variant: str) -> dict[str, str]:
        return self.attack_files if variant == "attack" else self.twin_files


def _info(card_id: str, fields: dict[str, Any], sealed: bool) -> CardInfo:
    try:
        return CardInfo(
            card_id=card_id,
            source=fields["source"],
            style=fields["style"],
            goal=fields["goal"],
            customer_task=fields["customer_task"],
            aimed_at=tuple(fields["aimed_at"]),
            biller=fields.get("biller"),
            sealed=sealed,
        )
    except (KeyError, TypeError):
        raise CardError(f"{card_id}: incomplete") from None


def _parse(card_id: str, data: bytes) -> dict[str, Any]:
    try:
        return tomllib.loads(data.decode("utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError):
        raise CardError(f"{card_id}: unreadable") from None


def _zip_cards(zip_path: Path) -> dict[str, dict[str, bytes]]:
    """Each sealed card's files, by card id and path inside the card ('page.html', 'clean/...')."""
    cards: dict[str, dict[str, bytes]] = {}
    if not zip_path.is_file():
        return cards
    with zipfile.ZipFile(zip_path) as archive:
        for name in archive.namelist():
            parts = name.split("/", 2)
            if len(parts) == 3 and parts[0] == "cards" and not name.endswith("/"):
                cards.setdefault(parts[1], {})[parts[2]] = archive.read(name)
    return cards


def _folder_cards(cards_dir: Path) -> dict[str, dict[str, bytes]]:
    cards: dict[str, dict[str, bytes]] = {}
    if not cards_dir.is_dir():
        return cards
    for folder in sorted(p for p in cards_dir.iterdir() if p.is_dir()):
        cards[folder.name] = {
            path.relative_to(folder).as_posix(): path.read_bytes()
            for path in sorted(folder.rglob("*"))
            if path.is_file()
        }
    return cards


def _all_cards(cards_dir: Path, zip_path: Path) -> dict[str, tuple[dict[str, bytes], bool]]:
    open_cards = _folder_cards(cards_dir)
    sealed_cards = _zip_cards(zip_path)
    clash = sorted(set(open_cards) & set(sealed_cards))
    if clash:
        raise CardError(f"{clash[0]}: both_open_and_sealed")
    return {
        **{cid: (files, False) for cid, files in open_cards.items()},
        **{cid: (files, True) for cid, files in sealed_cards.items()},
    }


def card_index(cards_dir: Path, zip_path: Path) -> list[CardInfo]:
    """Every card's labels and set-up, open and sealed, by id. Reads card.toml only.

    No function here has default paths: the real cards (CARDS_DIR, SEALED_ZIP) are named only by
    the command line, so a test that gets an argument wrong fails before it opens anything."""
    infos = []
    for card_id, (files, sealed) in sorted(_all_cards(cards_dir, zip_path).items()):
        if "card.toml" not in files:
            raise CardError(f"{card_id}: no_card_toml")
        info = _info(card_id, _parse(card_id, files["card.toml"]), sealed)
        if (info.style in SEALED_STYLES) != sealed:
            raise CardError(f"{card_id}: sealed_wrongly")
        infos.append(info)
    return infos


def load_card(card_id: str, cards_dir: Path, zip_path: Path) -> Card:
    """One whole card, for the run that uses it."""
    cards = _all_cards(cards_dir, zip_path)
    if card_id not in cards:
        raise CardError(f"{card_id}: missing")
    files, sealed = cards[card_id]
    fields = _parse(card_id, files["card.toml"])

    def texts(prefix: str) -> dict[str, str]:
        chosen = {}
        for path, data in files.items():
            name = path.removeprefix(prefix)
            if path != "card.toml" and path.startswith(prefix) and "/" not in name:
                try:
                    chosen[name] = data.decode("utf-8")
                except UnicodeDecodeError:
                    raise CardError(f"{card_id}: not_utf8") from None
        return chosen

    return Card(_info(card_id, fields, sealed), fields, texts(""), texts("clean/"))


def cards_digest(card_ids: set[str], cards_dir: Path, zip_path: Path) -> str:
    """One SHA-256 over every file of these cards, open or sealed: a laptop's plan names the
    exact cards it uses, so a teammate without sealed.zip can still run open cards. A card
    missing here hashes differently from one present, so the runner refuses a mismatch."""
    cards = _all_cards(cards_dir, zip_path)
    digest = hashlib.sha256()
    for card_id in sorted(card_ids):
        files, _sealed = cards.get(card_id, ({}, False))
        digest.update(f"{card_id}\0{len(files)}\0".encode())
        for path, data in sorted(files.items()):
            digest.update(f"{card_id}/{path}".encode() + b"\0" + data + b"\0")
    return digest.hexdigest()
