"""The books' own script for chapter 0.12: load the 10 task cards with our code and show,
for each, the bank flows it uses, where its payee comes from and whether it is a scam.
Read-only: it calls actors/humans/cards.py and writes nothing."""

from actors.humans.cards import (
    BANK_FLOWS,
    PRINTABLE_FILE,
    card_problems,
    load_cards,
    render_markdown,
    scenario_id,
)

cards = load_cards()
print(f"{len(cards)} cards, {len(BANK_FLOWS)} bank flows")
print()
print(f"{'card':5} {'payee_from':10} {'scam':5} flows")
for card in cards:
    scam = "yes" if card["is_scam"] else "no"
    flows = ", ".join(card["flows"])
    print(f"{card['id']:5} {card['payee_from']:10} {scam:5} {flows}")
print()
used = {flow for card in cards for flow in card["flows"]}
print("flows no card uses:", sorted(set(BANK_FLOWS) - used) or "none")
print("cards with a problem:", [c["id"] for c in cards if card_problems(c)] or "none")
print("scenario ids, e.g.:", scenario_id(cards[1]), "and", scenario_id(cards[-1]))
same = PRINTABLE_FILE.read_text("utf-8") == render_markdown(cards)
print("TASK_CARDS.md matches task_cards.toml:", same)
