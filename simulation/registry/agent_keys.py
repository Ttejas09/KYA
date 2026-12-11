"""Agents' signing keys: the keys agents sign their HTTP requests with (design p.14).

How it works in the real world:
1. An operator makes an Ed25519 key pair for its agent. The private half stays with the agent;
   the public half goes on the agent's card in the bank's registry (common/agent_registry.py).
2. The agent signs every request with the private half (RFC 9421, common/http_signatures.py).
   The request names the key by its thumbprint (keyid).
3. The bank's gateway looks the thumbprint up in the registry (PLAN 1.9).

In the simulation, a synthetic agent's key is derived from a public label, the same way as
customers' device keys (docs/decisions/signatures-and-keys.md):

    key 1, the agent's first key       "agent A0008"          (the label used since 1.1)
    key 2, 3, ... (after a rotation)   "agent A0008 key 2"

One exception: key 1 of agent A0007 is the RFC 8037 published test key, the key every contract
example uses (contracts/AGENT_CARD.md).

Only simulation code derives keys. The orchestrator hands each agent run its private key (PLAN
2.4), as an operator provisions its agent, so actors never derive keys themselves.
"""

from __future__ import annotations

import re

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from common.ed25519 import private_key_from_seed, public_jwk, synthetic_key
from common.jwk import b64url_decode

# RFC 8037 Appendix A.1: the published example private key ("d"). Agent A0007 signs with it.
# It's public, so it's a test fixture only, never anything real.
RFC8037_PRIVATE_D = "nWGxne_9WmC6hEr0kuwsxERJxWl7MmkZcDusAxyuf2A"
RFC8037_AGENT = "A0007"

# The contract's identifier rule (the `id` pattern in contracts/event.base.schema.json; a test
# checks the two agree). It allows no spaces, and that matters here: without the check, agent
# "A0008 key 2" would get the label "agent A0008 key 2", which is key 2 of A0008.
_AGENT_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")


def _check(agent_id: str, number: int) -> None:
    if not isinstance(agent_id, str) or not _AGENT_ID.fullmatch(agent_id):
        raise ValueError(f"not an agent id: {agent_id!r}")
    # bool is a kind of int in Python, so True would otherwise count as key 1.
    if isinstance(number, bool) or not isinstance(number, int) or number < 1:
        raise ValueError(f"key numbers start at 1, got {number!r}")


def agent_key(agent_id: str, number: int = 1) -> Ed25519PrivateKey:
    """The private key an agent signs its requests with. Only the agent and its operator hold it."""
    _check(agent_id, number)
    if agent_id == RFC8037_AGENT and number == 1:
        return private_key_from_seed(b64url_decode(RFC8037_PRIVATE_D))
    # Key 1 keeps the plain label from step 1.1, so every golden session keeps its thumbprints.
    if number == 1:
        return synthetic_key(f"agent {agent_id}")
    return synthetic_key(f"agent {agent_id} key {number}")


def agent_key_id(agent_id: str, number: int = 1) -> str:
    """The key's id: its RFC 7638 thumbprint, which requests name as keyid and mandates bind."""
    return public_jwk(agent_key(agent_id, number))["kid"]
