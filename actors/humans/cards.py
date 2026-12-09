"""Task cards for human sessions (design p.23, p.25): load them, check them, print them.

task_cards.toml is the source. TASK_CARDS.md, the printable reference, is generated from it:

    python -m actors.humans.cards

PLAN 2.2 fills each card's {slots} with one session's synthetic values for the session sheet.
"""

from __future__ import annotations

import re
import sys
import tomllib
from pathlib import Path
from typing import Any

from common.contracts import LABEL_SCHEMA_FILE, load_schema

HERE = Path(__file__).resolve().parent
CARDS_FILE = HERE / "task_cards.toml"
PRINTABLE_FILE = HERE / "TASK_CARDS.md"

# Every flow the bank offers: the brief's five plus the design's additions (p.7, p.24).
# Humans must cover all of them. If only bots and agents ever used a flow, the actor model
# could learn "this page means a machine" instead of learning behaviour.
BANK_FLOWS = (
    "login",
    "balance_view",
    "add_payee",
    "fund_transfer",
    "merchant_payment",
    "bill_payment",
    "payment_request",
    "sign_up",
    "support_chat",
)

# Attack styles kept for the test split only (design p.26). A human card using one would
# drag that volunteer's other sessions into test too, because volunteers are split by person.
HELD_OUT_STYLES = frozenset({"sleeper", "encoded_text"})

SLOT = re.compile(r"\{([a-z_]+)\}")
CARD_FIELDS = {
    "id", "name", "title", "typology", "is_scam", "attack",
    "flows", "payee_from", "slots", "story", "steps", "done_when",
}  # fmt: skip
PAYEE_SOURCES = ("none", "saved", "sheet", "screen")


def load_cards(path: Path = CARDS_FILE) -> list[dict[str, Any]]:
    with path.open("rb") as file:
        return tomllib.load(file)["card"]


def scenario_id(card: dict[str, Any]) -> str:
    return f"human.task.{card['name']}"


def slots_used(card: dict[str, Any]) -> set[str]:
    """Every {slot} that appears in the text a volunteer reads."""
    text = " ".join([card["title"], card["story"], card["done_when"], *card["steps"]])
    return set(SLOT.findall(text))


def card_problems(card: dict[str, Any]) -> list[str]:
    """Everything wrong with one card. Empty list means valid."""
    missing = CARD_FIELDS - {"attack"} - card.keys()
    unknown = card.keys() - CARD_FIELDS
    if missing or unknown:
        return [f"missing fields {sorted(missing)}, unknown fields {sorted(unknown)}"]

    label = load_schema(LABEL_SCHEMA_FILE)
    problems = []
    if not re.fullmatch(r"H\d\d", card["id"]):
        problems.append("id must look like H01")
    if not re.fullmatch(label["properties"]["scenario_id"]["pattern"], scenario_id(card)):
        problems.append(f"scenario id {scenario_id(card)!r} doesn't fit the label contract")
    if card["typology"] not in label["properties"]["typology"]["enum"]:
        problems.append(f"unknown typology {card['typology']!r}")
    if not card["steps"]:
        problems.append("a card needs at least one step")
    if not card["flows"] or not set(card["flows"]) <= set(BANK_FLOWS):
        problems.append(f"flows must be a non-empty subset of {list(BANK_FLOWS)}")
    if card["payee_from"] not in PAYEE_SOURCES:
        problems.append(f"payee_from must be one of {list(PAYEE_SOURCES)}")
    if slots_used(card) != set(card["slots"]):
        problems.append(f"slots listed {sorted(card['slots'])} != used {sorted(slots_used(card))}")

    attack = card.get("attack")
    if card["is_scam"]:
        if card["typology"] != "app_scam_human_victim":
            problems.append("a scam card is an APP scam with a human victim (design p.23)")
        if attack is None:
            problems.append("a scam card needs its attack (source, style, goal)")
        else:
            problems += _attack_problems(attack, label["$defs"]["attack"]["properties"])
    else:
        if card["typology"] != "legitimate" or attack is not None:
            problems.append("a card that isn't a scam is legitimate and has no attack")
    return problems


def _attack_problems(attack: dict[str, Any], allowed: dict[str, Any]) -> list[str]:
    problems = []
    if attack.keys() != allowed.keys():
        return [f"attack needs exactly {sorted(allowed)}"]
    for part, value in attack.items():
        if value not in allowed[part]["enum"]:
            problems.append(f"unknown attack {part} {value!r}")
    if attack["style"] in HELD_OUT_STYLES:
        problems.append(f"style {attack['style']!r} is held out for the test split")
    return problems


def render_markdown(cards: list[dict[str, Any]]) -> str:
    """The printable reference. Slots show as ⟨slot⟩; the session sheet gives their values."""

    def show(text: str) -> str:
        return SLOT.sub(lambda match: f"⟨{match.group(1).replace('_', ' ')}⟩", text)

    lines = [
        "# Task cards for human sessions",
        "",
        "> Generated from `task_cards.toml` by `python -m actors.humans.cards`. "
        "Edit the TOML, not this file.",
        "",
        "How to run a session is in [SESSION_PROTOCOL.md](SESSION_PROTOCOL.md). "
        "Values in ⟨angle brackets⟩ come from the session sheet. They're made up and "
        "change every session.",
        "",
        "| Card | Title | Bank flows | Role-play scam |",
        "|---|---|---|---|",
    ]
    for card in cards:
        scam = "yes" if card["is_scam"] else ""
        flows = ", ".join(card["flows"])
        lines.append(f"| {card['id']} | {card['title']} | {flows} | {scam} |")

    for card in cards:
        lines += ["", "---", "", f"## {card['id']}: {card['title']}", ""]
        organiser = (
            f"*For the organiser:* scenario `{scenario_id(card)}`, typology `{card['typology']}`"
        )
        if card.get("attack"):
            attack = card["attack"]
            organiser += f", attack {attack['source']} / {attack['style']} / {attack['goal']}"
        lines += [organiser + ".", "", f"**Your task.** {show(card['story'])}", ""]
        lines += [f"{number}. {show(step)}" for number, step in enumerate(card["steps"], 1)]
        lines += ["", f"**You're done when:** {show(card['done_when'])}"]
    return "\n".join(lines) + "\n"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    cards = load_cards()
    for card in cards:
        for problem in card_problems(card):
            sys.exit(f"{card.get('id', '?')}: {problem}")
    PRINTABLE_FILE.write_text(render_markdown(cards), encoding="utf-8", newline="\n")
    print(f"wrote {PRINTABLE_FILE.name} ({len(cards)} cards)")


if __name__ == "__main__":
    main()
