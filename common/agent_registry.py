"""The local agent registry: which AI agents the bank knows, and the keys they sign with (p.14).

How it works:
1. An operator registers an agent with the bank. The bank keeps one card per agent
   (contracts/agent_card.schema.json): who runs it, what it says it runs on, its public keys,
   and whether it is active or revoked, with the time of each.
2. A signed request names its key by thumbprint (keyid). The gateway (PLAN 1.9) asks
   card_for_key() which agent owns that key, and whether it was active at that moment.
3. A customer's phone grants a mandate only to an agent this registry lists as active, and only
   for a key on that agent's card (simulation/mandates/issue.py).

Every read names a moment, at_ms, and gets the card as the bank knew it just before then. That
is the state store's rule (contracts/STATE_STORE.md): something that happens at T is visible
only to decisions after T (AGENTS.md invariant 8). So:
- until registered_at has passed, the agent doesn't exist yet: None;
- once revoked_at has passed, the card reads revoked;
- before that, the card reads active with revoked_at null. A replay of an older session sees
  no hint of a revocation still to come.

Several keys on one card all count for the card's whole life: an operator running two signing
servers, or the overlap while it moves to a new key. A card can't say "this key was added in
March" or "retired in June". A key added or retired part-way is a new version of the card, a
timed write in the state store (PLAN 2.6), so a replay still sees the keys of its own moment.

What the registry refuses to hold (ValueError when it's built):
- a card that breaks the contract (common/contracts.card_problems: a missing field, a kid that
  isn't the key's own thumbprint, a private key);
- a weak (small-order) public key: any signature "verifies" under one, so it proves nothing;
- two cards for the same agent;
- one key on two agents' cards. A key must name exactly one agent. Otherwise a request signed
  with it couldn't say who signed it, and one operator's agent could act under another's name.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from common.contracts import card_problems
from common.ed25519 import public_key_from_jwk

# The seed file the bank's gateway loads (PLAN 1.9) and the state store will (PLAN 2.6, item 5).
# Written by `python kya.py registry write` from simulation/registry/roster.py, and committed,
# so the bank starts with it; tests/test_agent_registry_file.py fails if it goes stale.
REGISTRY_FILE = Path(__file__).resolve().parents[1] / "data" / "state" / "agent_registry.json"


def _check_moment(at_ms: int) -> None:
    # A moment is whole milliseconds since 1970, like every event time. Anything else (text, a
    # float, True, which Python counts as the int 1) is a caller's mistake, refused as ValueError
    # so it can never be mistaken for an answer about some other moment.
    if isinstance(at_ms, bool) or not isinstance(at_ms, int):
        raise ValueError(f"a moment is whole milliseconds since 1970, not {at_ms!r}")


def card_as_of(card: dict[str, Any], at_ms: int) -> dict[str, Any] | None:
    """The card as the bank knew it just before at_ms, or None if not registered by then."""
    _check_moment(at_ms)
    if card["registered_at"] >= at_ms:
        return None
    seen = copy.deepcopy(card)  # the caller may change its copy; the registry's own never changes
    revoked_at = card["revoked_at"]
    if revoked_at is not None and revoked_at >= at_ms:
        # The revocation is still in the future at this moment, so the bank knew nothing of it.
        seen["status"] = "active"
        seen["revoked_at"] = None
    return seen


class AgentRegistry:
    """Agent cards indexed two ways: by agent id (mandates) and by key id (request signatures)."""

    def __init__(self, cards: Iterable[dict[str, Any]]) -> None:
        self._cards: dict[str, dict[str, Any]] = {}  # agent_id -> card
        self._owners: dict[str, str] = {}  # key id (thumbprint) -> agent_id

        for card in cards:
            # 1. The card must keep the contract, so every later read can trust its fields.
            problems = card_problems(card)
            if problems:
                name = card.get("agent_id") if isinstance(card, dict) else None
                raise ValueError(f"agent card {name!r} breaks the contract: {'; '.join(problems)}")
            agent_id = card["agent_id"]

            # 2. One card per agent: a second card would make "is this agent active?" ambiguous.
            if agent_id in self._cards:
                raise ValueError(f"agent {agent_id} has two cards; the registry keeps one each")

            # 3. Every key must be strong, and must belong to this agent alone.
            for key in card["keys"]:
                try:
                    public_key_from_jwk(key)
                except ValueError as error:
                    raise ValueError(f"agent {agent_id}, key {key['kid']}: {error}") from None
                owner = self._owners.get(key["kid"])
                if owner is not None:
                    raise ValueError(
                        f"key {key['kid']} is on the cards of both {owner} and {agent_id};"
                        " a key names exactly one agent"
                    )
                self._owners[key["kid"]] = agent_id

            # A copy, so changing the caller's card later can't change the registry.
            self._cards[agent_id] = copy.deepcopy(card)

    # Ids come from outside (a mandate, a request's keyid). One that isn't text can't name any
    # agent or key, so it is simply unknown: None, never a crash (found by the 1.8 review).

    def card(self, agent_id: str, at_ms: int) -> dict[str, Any] | None:
        """This agent's card as the bank knew it just before at_ms; None if unknown then."""
        _check_moment(at_ms)
        card = self._cards.get(agent_id) if isinstance(agent_id, str) else None
        return None if card is None else card_as_of(card, at_ms)

    def card_for_key(self, key_id: str, at_ms: int) -> dict[str, Any] | None:
        """The card of the agent that owns this key (a thumbprint), as known just before at_ms."""
        _check_moment(at_ms)
        agent_id = self._owners.get(key_id) if isinstance(key_id, str) else None
        return None if agent_id is None else self.card(agent_id, at_ms)


def read_registry(path: Path) -> AgentRegistry:
    """Load a registry file: a JSON list of agent cards (`python kya.py registry write`).

    Raises ValueError for any file that isn't a usable registry (OSError if it can't be read).
    The JSON must be strict, as for the mandate header (common/mandate_header.py): no name used
    twice in one object (which copy counts would depend on the reader), no NaN or Infinity, no
    half a UTF-16 pair, and no nesting so deep that Python's reader gives up.
    """
    try:
        cards = json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=_unique_names)
    except RecursionError:
        raise ValueError(f"{path}: nested too deep to be a registry file") from None
    try:
        json.dumps(cards, ensure_ascii=False, allow_nan=False).encode("utf-8")
    except ValueError:  # NaN or Infinity; a lone surrogate gives UnicodeEncodeError, a ValueError
        raise ValueError(f"{path}: not strict JSON (NaN, Infinity or a lone surrogate)") from None
    if not isinstance(cards, list):
        raise ValueError(f"{path}: a registry file is a JSON list of agent cards")
    return AgentRegistry(cards)


def _unique_names(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    names = [name for name, _ in pairs]
    if len(set(names)) != len(names):
        raise ValueError("a name is used twice in one JSON object")
    return dict(pairs)
