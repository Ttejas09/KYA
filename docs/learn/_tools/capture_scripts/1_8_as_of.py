"""Book 1, chapter 1.8: one agent card read at several moments. The books' own script.

Loads the committed registry file exactly as the bank does (read_registry(REGISTRY_FILE)) and
reads agent A0011's card, by agent id and by key id, at moments around its registration and
its revocation. Times are printed in India time. Then it shows three refusals: a moment that
isn't whole milliseconds, a key placed on two cards, and an id that isn't text. Only public key
ids are printed. Writes nothing.
"""

import copy
import json
import sys
from datetime import UTC, datetime, timedelta, timezone

from common.agent_registry import REGISTRY_FILE, AgentRegistry, read_registry

sys.stdout.reconfigure(encoding="utf-8")
IST = timezone(timedelta(hours=5, minutes=30))
HOUR = 3_600_000


def india(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, UTC).astimezone(IST).strftime("%Y-%m-%d %H:%M")


def seen(card: dict | None) -> str:
    if card is None:
        return "None (unknown)"
    revoked = "None" if card["revoked_at"] is None else india(card["revoked_at"])
    return f"status {card['status']:<7} revoked_at {revoked}"


registry = read_registry(REGISTRY_FILE)
cards = json.loads(REGISTRY_FILE.read_text("utf-8"))  # the same file, for the raw cards
print(f"{REGISTRY_FILE.name}: {len(cards)} cards")
a0011 = next(card for card in cards if card["agent_id"] == "A0011")
registered, revoked = a0011["registered_at"], a0011["revoked_at"]
kid = a0011["keys"][0]["kid"]
print(f"A0011 registered {india(registered)}, revoked {india(revoked)} (India time)")
print(f"its key id: {kid}")
print()
moments = [
    ("an hour before registration", registered - HOUR),
    ("at the registration moment", registered),
    ("1 ms after registration", registered + 1),
    ("1 ms before revocation", revoked - 1),
    ("at the revocation moment", revoked),
    ("1 ms after revocation", revoked + 1),
]
for words, moment in moments:
    print(f"{words:<29} card(): {seen(registry.card('A0011', moment))}")
print(
    f"{'1 ms after, by key id':<29} card_for_key(): {seen(registry.card_for_key(kid, revoked + 1))}"
)
print()
try:
    registry.card("A0011", 1.5)
except ValueError as error:
    print("card('A0011', 1.5):", error)
twin = copy.deepcopy(next(card for card in cards if card["agent_id"] == "A0010"))
twin["agent_id"] = "A0012"
try:
    AgentRegistry([*cards, twin])
except ValueError as error:
    print("a copy of A0010's card as A0012:", error)
print("card(42, ...):", registry.card(42, revoked + 1))
