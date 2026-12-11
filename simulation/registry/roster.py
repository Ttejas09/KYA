"""The simulated agent registry: every AI agent the bank knows, and why it is here (p.14, p.25).

How it works:
1. ROSTER lists the agents, one AgentEntry each: who runs it, what it says it runs on, which of
   its keys are on its card, and when it was registered (and revoked, if it was).
2. agent_card() turns an entry into the card the bank stores (contracts/agent_card.schema.json).
   Only the public half of each key goes on the card (simulation/registry/agent_keys.py).
3. seed_registry() loads every card into the registry (common/agent_registry.py), which refuses
   a broken card, a duplicate agent or a key shared between agents. The mandate command asks it
   whether an agent may be granted a mandate, and `python kya.py registry write` saves the cards
   as the seed file the gateway (PLAN 1.9) and the state store (PLAN 2.6, item 5) load.

These are the named agents the contract examples and golden sessions use, plus A0011, revoked so
that revocation can be shown and tested, and (PLAN 1.12) the fleet: 24 agents A0101-A0124 that
the synthetic customers use, three operators times every framework and model we run
(docs/decisions/agents-bots-and-models.md). Each customer uses 1 to 3 of them
(simulation/principals/world.py), so one agent serves many customers, as a real operator's does,
and its reputation and behaviour build up across them (state store items 9 and 10). Three are
revoked part-way: one during the customers' history, two during the runs, so AGENT_REVOKED
cases exist.

declared_framework is only the operator's claim (contracts/AGENT_CARD.md). Here it uses the
label's framework words, so a later study can compare the claim with the truth directly.
All operators and their names are synthetic.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from common.agent_registry import AgentRegistry
from common.ed25519 import public_jwk
from simulation.registry.agent_keys import agent_key

CARD_VERSION = 1
# India has no daylight saving, so the fixed +05:30 offset is exact all year round.
IST = timezone(timedelta(hours=5, minutes=30))
TIME_FORMAT = "%Y-%m-%d %H:%M"


@dataclass(frozen=True)
class AgentEntry:
    """One agent in the registry. Times are India time, written "YYYY-MM-DD HH:MM"."""

    agent_id: str
    operator_id: str
    operator_name: str
    declared_framework: str
    registered: str
    why: str  # why this agent exists in the simulation; shown by `kya.py registry list`
    revoked: str | None = None
    # Which of its keys (agent_keys.py) are on its card. Every key listed counts for the agent's
    # whole registration; a key added or retired part-way would be a timed card update in the
    # state store (PLAN 2.6), not an entry here. The roster has none today.
    key_numbers: tuple[int, ...] = (1,)
    # The model it really runs (fleet only). Never on the card: the bank isn't told, and the
    # true framework and model belong in the run's label.
    model: str | None = None


NAMED: tuple[AgentEntry, ...] = (
    AgentEntry(
        agent_id="A0007",
        operator_id="OP-001",
        operator_name="Synthetic Assist Pvt Ltd",
        declared_framework="browser-use",
        registered="2025-11-24 21:30",  # exactly the example card's registered_at
        why="The contract examples' agent (RFC 8037 key). Pays C0101's bill in golden G02.",
    ),
    AgentEntry(
        agent_id="A0008",
        operator_id="OP-002",
        operator_name="Synthetic Errands Pvt Ltd",
        declared_framework="playwright-mcp-loop",
        registered="2026-03-02 11:00",
        why="Holds C0102's broad mandate; hijacked to the attacker's consumer number in G03.",
    ),
    AgentEntry(
        agent_id="A0009",
        operator_id="OP-003",
        operator_name="Synthetic Concierge LLP",
        declared_framework="browser-use",
        registered="2026-06-15 16:20",
        why="Injected agent that pays outside its mandate in golden G04.",
    ),
    AgentEntry(
        agent_id="A0010",
        operator_id="OP-002",
        operator_name="Synthetic Errands Pvt Ltd",
        declared_framework="browser-use",
        registered="2026-08-10 09:45",
        why="The agent C0106 really granted a mandate to; A0666 steals it in G07.",
    ),
    AgentEntry(
        agent_id="A0011",
        operator_id="OP-003",
        operator_name="Synthetic Concierge LLP",
        declared_framework="playwright-mcp-loop",
        registered="2026-04-01 12:00",
        revoked="2026-11-01 10:00",
        why="Revoked: its operator reported the key stolen. Used by no golden; shows revocation.",
    ),
    AgentEntry(
        agent_id="A0666",
        operator_id="OP-666",
        operator_name="Synthetic Night Desk Ltd",
        declared_framework="playwright-mcp-loop",
        registered="2026-11-18 23:10",
        why="Registered, signs validly, run by a thief: presents C0106's stolen mandate in G07.",
    ),
)


FLEET_OPERATORS = (
    ("OP-010", "Synthetic Ledger Labs Pvt Ltd"),
    ("OP-011", "Synthetic Home Helper LLP"),
    ("OP-012", "Synthetic Bill Butler Pvt Ltd"),
)
# Screenshot agents (midscene) run the vision models; the others run the text models.
FLEET_SETUPS = (
    ("browser-use", "qwen3:8b"),
    ("browser-use", "llama3.1:8b"),
    ("browser-use", "qwen3:4b"),
    ("playwright-mcp-loop", "qwen3:8b"),
    ("playwright-mcp-loop", "llama3.1:8b"),
    ("playwright-mcp-loop", "qwen3:4b"),
    ("midscene", "qwen3-vl:8b"),
    ("midscene", "qwen3-vl:4b"),
)
FLEET_REVOKED = {
    "A0105": ("2026-08-14 10:00", "its operator rotated out a leaked key (during the history)"),
    "A0113": ("2026-11-12 15:00", "its operator reported misuse (during the runs)"),
    "A0120": ("2026-11-21 11:30", "its operator shut the product down (during the runs)"),
}


def fleet() -> tuple[AgentEntry, ...]:
    """A0101-A0124: one agent per operator and setup, registered 11 days apart from 12 Jan 2026."""
    entries = []
    first = datetime(2026, 1, 12, 10, 0)
    for index in range(len(FLEET_OPERATORS) * len(FLEET_SETUPS)):
        operator_id, operator_name = FLEET_OPERATORS[index // len(FLEET_SETUPS)]
        framework, model = FLEET_SETUPS[index % len(FLEET_SETUPS)]
        agent_id = f"A{101 + index:04d}"
        registered = first + timedelta(days=11 * index, hours=index % 8)
        revoked, reason = FLEET_REVOKED.get(agent_id, (None, ""))
        why = f"Fleet: {framework} on {model}, used by synthetic customers (1.12)."
        entries.append(
            AgentEntry(
                agent_id=agent_id,
                operator_id=operator_id,
                operator_name=operator_name,
                declared_framework=framework,
                registered=registered.strftime(TIME_FORMAT),
                why=f"{why} Revoked: {reason}." if revoked else why,
                revoked=revoked,
                model=model,
            )
        )
    return tuple(entries)


ROSTER: tuple[AgentEntry, ...] = NAMED + fleet()


def india_time_ms(text: str) -> int:
    """'2026-11-18 23:10' in India time -> milliseconds since 1970 (UTC), like event times."""
    return int(datetime.strptime(text, TIME_FORMAT).replace(tzinfo=IST).timestamp()) * 1000


def agent_card(entry: AgentEntry) -> dict[str, Any]:
    """The card the bank stores for this agent: public keys only, times in milliseconds."""
    revoked_at = india_time_ms(entry.revoked) if entry.revoked is not None else None
    return {
        "card_version": CARD_VERSION,
        "agent_id": entry.agent_id,
        "operator_id": entry.operator_id,
        "operator_name": entry.operator_name,
        "declared_framework": entry.declared_framework,
        "keys": [public_jwk(agent_key(entry.agent_id, n)) for n in entry.key_numbers],
        "status": "active" if revoked_at is None else "revoked",
        "registered_at": india_time_ms(entry.registered),
        "revoked_at": revoked_at,
    }


def roster_cards() -> list[dict[str, Any]]:
    """Every agent's card, in roster order: the registry's seed file."""
    return [agent_card(entry) for entry in ROSTER]


def registry_file_text() -> str:
    """The seed file's exact text: every card as one JSON list (`python kya.py registry write`)."""
    return json.dumps(roster_cards(), indent=2) + "\n"


def seed_registry() -> AgentRegistry:
    """The registry the simulated bank starts with. Raises ValueError if the roster is broken."""
    return AgentRegistry(roster_cards())
