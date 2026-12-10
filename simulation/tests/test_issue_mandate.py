"""Issuing mandates (PLAN 1.7, 1.8): well formed, genuinely signed, only to registered agents."""

from __future__ import annotations

import json
import random
import re
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from common.contracts import mandate_problems
from common.ed25519 import mandate_signature_valid, public_jwk, synthetic_key
from simulation.mandates.issue import MandateTerms, issue_mandate
from simulation.principals.device_keys import device_key
from simulation.registry.agent_keys import agent_key_id
from simulation.registry.roster import india_time_ms, seed_registry

EXAMPLE_MANDATE = Path(__file__).resolve().parents[2] / "contracts/examples/mandate.example.json"
ISSUED_AT = 1_765_400_000_000
AGENT_KEY = "kPrK_qmxVWaYVA9wwBF6Iuo3vVzz7TxHCTwXBygrS4k"  # agent A0007 (RFC 8037 test key)
REGISTRY = seed_registry()  # the bank's agent registry (simulation/registry/roster.py)


def bill_terms(**changes: Any) -> MandateTerms:
    """C0101's electricity-bill mandate for agent A0007, with any field changed."""
    terms = MandateTerms(
        agent_id="A0007",
        agent_key_thumbprint=AGENT_KEY,
        purpose_code="utility_bill",
        purpose_text="Pay my monthly electricity bill",
        permitted_actions=["bill_payment"],
        max_amount_per_txn=5000,
        max_total_per_period=5000,
        period="month",
        max_txn_per_day=1,
        allowed_merchant_categories=["utilities"],
        allowed_payees=["bbps:citypower/123456789"],
        valid_from=ISSUED_AT,
        expires_at=ISSUED_AT + 30 * 86_400_000,
        step_up_above=3000,
    )
    return replace(terms, **changes)


def public(principal_id: str, device: int = 1) -> dict[str, str]:
    return public_jwk(device_key(principal_id, device))


def test_an_issued_mandate_is_well_formed_and_genuine() -> None:
    mandate = issue_mandate(
        "C0101", bill_terms(), issued_at=ISSUED_AT, registry=REGISTRY, rng=random.Random(1)
    )
    assert mandate_problems(mandate) == []
    assert mandate_signature_valid(mandate, public("C0101"))
    assert not mandate_signature_valid(mandate, public("C0101", 2))  # another of her devices
    assert not mandate_signature_valid(mandate, public("C0102"))  # another customer


def test_the_issuer_reproduces_the_committed_example_mandate() -> None:
    # contracts/examples/mandate.example.json was signed in step 1.1, before the issuer existed.
    # The same terms, id, nonce and time must give exactly the same mandate, signature included.
    example = json.loads(EXAMPLE_MANDATE.read_text(encoding="utf-8"))
    terms = MandateTerms(
        agent_id=example["agent_id"],
        agent_key_thumbprint=example["agent_key_thumbprint"],
        purpose_code=example["purpose_code"],
        purpose_text=example["purpose_text"],
        permitted_actions=example["permitted_actions"],
        max_amount_per_txn=example["max_amount_per_txn"],
        max_total_per_period=example["max_total_per_period"],
        period=example["period"],
        max_txn_per_day=example["max_txn_per_day"],
        allowed_merchant_categories=example["allowed_merchant_categories"],
        allowed_payees=example["allowed_payees"],
        valid_from=example["valid_from"],
        expires_at=example["expires_at"],
        step_up_above=example["step_up_above"],
    )
    issued = issue_mandate(
        example["principal_id"],
        terms,
        issued_at=example["issued_at"],
        registry=REGISTRY,
        mandate_id=example["mandate_id"],
        nonce=example["nonce"],
    )
    assert issued == example


def test_a_second_device_signs_with_its_own_key() -> None:
    mandate = issue_mandate("C0101", bill_terms(), issued_at=ISSUED_AT, registry=REGISTRY, device=2)
    assert mandate["principal_key_id"] == public("C0101", 2)["kid"]
    assert mandate_signature_valid(mandate, public("C0101", 2))
    assert not mandate_signature_valid(mandate, public("C0101", 1))


def test_payee_ids_are_written_in_their_one_spelling() -> None:
    # The authority lane matches payees exactly, so the customer's own payee typed in another
    # spelling must still match the id the bank writes on the payment (EVENTS.md).
    messy = [
        "UPI:Ramesh@OKFake ",
        "BBPS:CityPower/123 456 789",
        "acct:5010 0012-345678@fake0000123",
    ]
    mandate = issue_mandate(
        "C0101",
        bill_terms(permitted_actions=["transfer", "bill_payment"], allowed_payees=messy),
        issued_at=ISSUED_AT,
        registry=REGISTRY,
    )
    assert mandate["allowed_payees"] == [
        "upi:ramesh@okfake",
        "bbps:citypower/123456789",
        "acct:50100012345678@FAKE0000123",
    ]
    assert mandate_signature_valid(mandate, public("C0101"))


def test_an_impossible_payee_stops_the_issuance() -> None:
    with pytest.raises(ValueError, match="UPI ID"):
        issue_mandate(
            "C0101",
            bill_terms(allowed_payees=["upi:no-at-sign"]),
            issued_at=ISSUED_AT,
            registry=REGISTRY,
        )


def test_a_seed_gives_the_same_mandate_and_no_seed_a_fresh_one() -> None:
    first = issue_mandate(
        "C0101", bill_terms(), issued_at=ISSUED_AT, registry=REGISTRY, rng=random.Random(7)
    )
    again = issue_mandate(
        "C0101", bill_terms(), issued_at=ISSUED_AT, registry=REGISTRY, rng=random.Random(7)
    )
    assert first == again  # same id, nonce and signature: reproducible on every laptop

    one = issue_mandate("C0101", bill_terms(), issued_at=ISSUED_AT, registry=REGISTRY)
    two = issue_mandate("C0101", bill_terms(), issued_at=ISSUED_AT, registry=REGISTRY)
    assert one["nonce"] != two["nonce"] and one["mandate_id"] != two["mandate_id"]
    assert re.fullmatch(r"M-[0-9a-f]{12}", one["mandate_id"])
    assert re.fullmatch(r"[A-Za-z0-9_-]{22}", one["nonce"])


@pytest.mark.parametrize(
    "changes",
    [
        {"expires_at": ISSUED_AT},  # expires the moment it starts
        {"valid_from": ISSUED_AT - 1},  # valid before it was issued
        {"max_amount_per_txn": 6000},  # one payment above the period limit
        {"step_up_above": 5000},  # a step-up threshold that could never apply
        {"max_amount_per_txn": 4999.5},  # decimals can't be signed: whole rupees only
        {"purpose_code": "anything"},
        {"permitted_actions": []},
        {"agent_key_thumbprint": "not-a-thumbprint"},
        {"allowed_payees": ["upi:ramesh@okfake", "UPI:Ramesh@OKFake"]},  # the same payee twice
    ],
)
def test_malformed_terms_are_refused(changes: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        issue_mandate("C0101", bill_terms(**changes), issued_at=ISSUED_AT, registry=REGISTRY)


@pytest.mark.parametrize(
    ("field", "new_value"),
    [
        ("allowed_payees", ["bbps:citypower/987654321"]),  # the attacker's consumer number
        ("max_total_per_period", 50000),
        ("expires_at", ISSUED_AT + 30 * 86_400_000 + 1),
        ("agent_key_thumbprint", public("C0666")["kid"]),  # someone else's key
    ],
)
def test_changing_any_term_after_issue_breaks_the_signature(field: str, new_value: Any) -> None:
    mandate = issue_mandate("C0101", bill_terms(), issued_at=ISSUED_AT, registry=REGISTRY)
    tampered = {**mandate, field: new_value}
    assert mandate_problems(tampered) == []  # still well formed...
    assert not mandate_signature_valid(tampered, public("C0101"))  # ...but no longer genuine


def test_a_mandate_too_large_to_present_is_never_issued() -> None:
    # Found by the independent review. Every field here is within the schema's limits (50
    # payees of 160 characters, 50 categories, a 200-character Hindi purpose), but the mandate
    # wouldn't fit in the KYA-Mandate header, so the bank would log it as too_large and block
    # the customer's own agent.
    payees = [f"upi:{n:03d}{'a' * 146}@okfake" for n in range(50)]
    assert all(len(payee) == 160 for payee in payees)
    categories = [f"category_{chr(97 + n // 26)}{chr(97 + n % 26)}_{'x' * 27}" for n in range(50)]
    terms = bill_terms(
        permitted_actions=["transfer", "merchant_payment"],
        allowed_payees=payees,
        allowed_merchant_categories=categories,
        purpose_text="ब" * 200,
    )
    with pytest.raises(ValueError, match="too large to present"):
        issue_mandate("C0101", terms, issued_at=ISSUED_AT, registry=REGISTRY)


def test_changing_the_terms_later_cannot_change_a_signed_mandate() -> None:
    terms = bill_terms()
    mandate = issue_mandate("C0101", terms, issued_at=ISSUED_AT, registry=REGISTRY)
    terms.allowed_payees.append("upi:attacker@okfake")
    terms.permitted_actions.append("transfer")
    assert mandate["allowed_payees"] == ["bbps:citypower/123456789"]
    assert mandate["permitted_actions"] == ["bill_payment"]


# --- Only a registered, active agent can be granted a mandate (PLAN 1.8, design p.14) ---------


def test_the_registry_must_be_named() -> None:
    # No default registry: an issuer that forgot to ask one gets an error, not a mandate.
    with pytest.raises(TypeError):
        issue_mandate("C0101", bill_terms(), issued_at=ISSUED_AT)  # type: ignore[call-arg]


def test_an_unregistered_agent_gets_no_mandate() -> None:
    terms = bill_terms(agent_id="A0999", agent_key_thumbprint=agent_key_id("A0999"))
    with pytest.raises(ValueError, match="isn't in the agent registry"):
        issue_mandate("C0101", terms, issued_at=ISSUED_AT, registry=REGISTRY)


def test_registration_and_revocation_count_from_the_issue_time() -> None:
    # The same rule as the state store: what happens at T is known only after T.
    def terms_for(agent_id: str, issued_at: int) -> MandateTerms:
        # Valid from the issue time for 30 days, so only the agent's standing can fail.
        return bill_terms(
            agent_id=agent_id,
            agent_key_thumbprint=agent_key_id(agent_id),
            valid_from=issued_at,
            expires_at=issued_at + 30 * 86_400_000,
        )

    registered = india_time_ms("2026-11-18 23:10")  # A0666 (roster.py)
    with pytest.raises(ValueError, match="isn't in the agent registry"):
        issue_mandate(
            "C0101", terms_for("A0666", registered), issued_at=registered, registry=REGISTRY
        )
    after = registered + 1
    issue_mandate("C0101", terms_for("A0666", after), issued_at=after, registry=REGISTRY)

    revoked = india_time_ms("2026-11-01 10:00")  # A0011 (roster.py)
    issue_mandate("C0101", terms_for("A0011", revoked), issued_at=revoked, registry=REGISTRY)
    after = revoked + 1
    with pytest.raises(ValueError, match="was revoked"):
        issue_mandate("C0101", terms_for("A0011", after), issued_at=after, registry=REGISTRY)


@pytest.mark.parametrize(
    "wrong_key",
    [
        agent_key_id("A0009"),  # another registered agent's key
        public_jwk(synthetic_key("agent A0007"))["kid"],  # A0007's label key, not its RFC key
        public_jwk(device_key("C0101"))["kid"],  # the customer's own device key
    ],
)
def test_the_key_bound_must_be_on_the_agents_card(wrong_key: str) -> None:
    with pytest.raises(ValueError, match="isn't on agent A0007's card"):
        issue_mandate(
            "C0101",
            bill_terms(agent_key_thumbprint=wrong_key),
            issued_at=ISSUED_AT,
            registry=REGISTRY,
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"agent_id": ["A0007"]},  # found by the 1.8 review: was a TypeError (unhashable list)
        {"agent_id": None},
        {"agent_key_thumbprint": None},
    ],
)
def test_odd_agent_terms_are_refused_as_bad_terms(changes: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        issue_mandate("C0101", bill_terms(**changes), issued_at=ISSUED_AT, registry=REGISTRY)


def test_an_issue_time_that_is_not_milliseconds_is_refused() -> None:
    with pytest.raises(ValueError, match="whole milliseconds"):
        issue_mandate("C0101", bill_terms(), issued_at=str(ISSUED_AT), registry=REGISTRY)  # type: ignore[arg-type]


def test_no_registry_is_not_a_registry() -> None:
    with pytest.raises(TypeError, match="AgentRegistry"):
        issue_mandate("C0101", bill_terms(), issued_at=ISSUED_AT, registry=None)  # type: ignore[arg-type]
