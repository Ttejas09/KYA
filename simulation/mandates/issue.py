"""Issuing a mandate: what the customer's phone does when they grant an agent permission (p.11).

The steps, in order:
1. The customer chooses the terms (MandateTerms): which agent and its key, the purpose, the
   limits, the bound payees and the validity window. The phone then asks the bank's agent
   registry (PLAN 1.8, common/agent_registry.py) about the agent, as of the issue time. It
   must be registered and not revoked, and the key must be one on its card. A mandate can't be
   granted to an agent the bank doesn't know, or bind a key the agent doesn't sign with.
2. Every bound payee id is rewritten in its one normalised spelling (common/identifiers.py). The
   authority lane compares a payment's payee with these ids exactly (p.15), so a mandate that
   said "UPI:Ramesh@OKFake" would otherwise refuse the customer's own payee.
3. The phone adds the identity and validity fields: a new mandate id and nonce, and the time.
4. The phone signs with the customer's device key (common/ed25519.sign_mandate). Signing also
   writes that key's id into principal_key_id, so the key id is covered by the signature too.
5. Before handing the mandate over, the phone checks its own work: it must be well formed
   (common/contracts.mandate_problems), its signature must verify with the public half of the
   key, and it must fit in the KYA-Mandate header the agent will carry it in. A mandate that
   fails any check is refused here, never handed to an agent.

Reproducible on purpose (AGENTS.md invariant 9): simulation runs pass a seeded random.Random,
so the mandate id and nonce, and therefore the signed bytes, are the same on every laptop. A
real issuance (the command line without --seed) draws them from the operating system.
"""

from __future__ import annotations

import random
import secrets
from dataclasses import dataclass
from typing import Any

from common.agent_registry import AgentRegistry
from common.contracts import mandate_problems
from common.ed25519 import mandate_signature_valid, public_jwk, sign_mandate
from common.identifiers import normalise_payee_id
from common.jwk import b64url
from common.mandate_header import MAX_HEADER_LENGTH, encode_mandate_header
from simulation.principals.device_keys import device_key

MANDATE_FORMAT_VERSION = 1  # the "version" field: the format in contracts/mandate.schema.json
NONCE_BYTES = 16  # 128 random bits: two mandates never share a nonce by chance
MANDATE_ID_BYTES = 6  # 12 hex digits after "M-"


@dataclass
class MandateTerms:
    """What the customer agrees to when granting a mandate (the design's field groups, p.11).

    Amounts are whole rupees; times are milliseconds since 1970 (contracts/MANDATE.md).
    """

    # Who may act: the one agent, and the key it must sign its requests with (p.14).
    agent_id: str
    agent_key_thumbprint: str
    # Purpose: what the customer wants done. Goal drift compares the session with it (p.17).
    purpose_code: str
    purpose_text: str
    # Scope: which kinds of payment, and the limits.
    permitted_actions: list[str]
    max_amount_per_txn: int
    max_total_per_period: int
    period: str
    max_txn_per_day: int
    allowed_merchant_categories: list[str]
    # Payee binding. An empty list means any payee in the allowed categories: a broad mandate.
    allowed_payees: list[str]
    # Validity.
    valid_from: int
    expires_at: int
    step_up_above: int | None = None
    currency: str = "INR"


def _random_bytes(count: int, rng: random.Random | None) -> bytes:
    # A seeded rng gives the same bytes on every run (simulations). Without one, the bytes come
    # from the operating system (a real issuance, where the nonce must be unpredictable).
    return rng.randbytes(count) if rng is not None else secrets.token_bytes(count)


def new_mandate_id(rng: random.Random | None = None) -> str:
    """A fresh mandate id, e.g. M-3f9a0c41b2d7."""
    return "M-" + _random_bytes(MANDATE_ID_BYTES, rng).hex()


def new_nonce(rng: random.Random | None = None) -> str:
    """A fresh nonce: 16 random bytes as 22 characters of base64url."""
    return b64url(_random_bytes(NONCE_BYTES, rng))


def agent_card_for_mandate(registry: AgentRegistry, agent_id: str, at_ms: int) -> dict[str, Any]:
    """The agent's card, if a mandate may be granted to it at this moment. Else ValueError."""
    card = registry.card(agent_id, at_ms)
    if card is None:
        raise ValueError(
            f"agent {agent_id} isn't in the agent registry at the issue time;"
            " only a registered agent can be granted a mandate"
        )
    if card["status"] != "active":
        raise ValueError(
            f"agent {agent_id} was revoked before the issue time;"
            " a revoked agent can't be granted a mandate"
        )
    return card


def issue_mandate(
    principal_id: str,
    terms: MandateTerms,
    *,
    issued_at: int,
    registry: AgentRegistry,
    device: int = 1,
    rng: random.Random | None = None,
    mandate_id: str | None = None,
    nonce: str | None = None,
) -> dict[str, Any]:
    """A mandate from this customer to terms.agent_id, signed by their device key.

    Raises ValueError instead of returning a mandate that isn't well formed, or one for an agent
    the registry doesn't list as active at issued_at. The registry has no default: every issuer
    (the command line, the goldens, the orchestrator) must say which registry it asked. The
    mandate id and nonce are drawn from rng, in that order, unless the caller gives them; the
    golden sessions give both, so their committed files never change.
    """
    # Step 1: the agent and its key, as the bank's registry knew them at the issue time.
    if not isinstance(registry, AgentRegistry):
        # A programming mistake, not bad terms: no registry was asked, so nothing is issued.
        raise TypeError(f"issue_mandate needs the AgentRegistry it asked, not {registry!r}")
    card = agent_card_for_mandate(registry, terms.agent_id, issued_at)
    if terms.agent_key_thumbprint not in [key["kid"] for key in card["keys"]]:
        # Binding a key the agent doesn't sign with would make every one of its payments fail
        # the authenticity lane's key check (AGENT_KEY_MISMATCH, block; design p.14).
        raise ValueError(
            f"key {terms.agent_key_thumbprint!r} isn't on agent {terms.agent_id}'s card;"
            " a mandate binds a key the agent really signs with"
        )

    key = device_key(principal_id, device)
    if mandate_id is None:
        mandate_id = new_mandate_id(rng)
    if nonce is None:
        nonce = new_nonce(rng)

    # Step 2: one spelling per payee. normalise_payee_id raises ValueError for anything that
    # can't be a payee, so an impossible payee stops the issuance instead of being guessed at.
    payees = [normalise_payee_id(payee) for payee in terms.allowed_payees]

    # Step 3: every field, in the order the design and the schema list them. The order doesn't
    # change the signed bytes (canonical JSON sorts the keys); it keeps the files readable.
    # Lists are copied, so changing the terms afterwards can't change a signed mandate.
    unsigned: dict[str, Any] = {
        "mandate_id": mandate_id,
        "version": MANDATE_FORMAT_VERSION,
        "principal_id": principal_id,
        "principal_key_id": public_jwk(key)["kid"],
        "agent_id": terms.agent_id,
        "agent_key_thumbprint": terms.agent_key_thumbprint,
        "purpose_code": terms.purpose_code,
        "purpose_text": terms.purpose_text,
        "permitted_actions": list(terms.permitted_actions),
        "currency": terms.currency,
        "max_amount_per_txn": terms.max_amount_per_txn,
        "max_total_per_period": terms.max_total_per_period,
        "period": terms.period,
        "max_txn_per_day": terms.max_txn_per_day,
        "allowed_merchant_categories": list(terms.allowed_merchant_categories),
        "allowed_payees": payees,
        "issued_at": issued_at,
        "valid_from": terms.valid_from,
        "expires_at": terms.expires_at,
        "nonce": nonce,
        "step_up_above": terms.step_up_above,
    }

    # Step 4: sign. A decimal amount already fails here, because signed data holds whole
    # numbers only (common/canonical.py).
    signed = sign_mandate(unsigned, key)

    # Step 5: check our own work before any agent sees it.
    problems = mandate_problems(signed)
    if problems:
        raise ValueError("refusing to issue a malformed mandate: " + "; ".join(problems))
    if not mandate_signature_valid(signed, public_jwk(key)):
        raise ValueError("refusing to issue a mandate whose signature doesn't verify")
    # Well formed isn't enough. The schema allows 50 payees of up to 160 characters, 50
    # categories of any length and a 200-character purpose; together they can pass the header
    # limit (measured: 15,418 characters). The bank would log such a mandate as too_large and
    # block the customer's own agent, so the phone refuses to issue it (found by the review).
    header_length = len(encode_mandate_header(signed))
    if header_length > MAX_HEADER_LENGTH:
        raise ValueError(
            f"refusing to issue a mandate too large to present: {header_length:,} characters"
            f" in the KYA-Mandate header, above the limit of {MAX_HEADER_LENGTH:,}."
            " Bind fewer payees or categories."
        )
    return signed
