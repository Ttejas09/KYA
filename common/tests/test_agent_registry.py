"""The local agent registry (PLAN 1.8, design p.14): cards by agent and by key, as of a moment."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from common.agent_registry import AgentRegistry, card_as_of, read_registry
from common.contracts import CONTRACTS_DIR
from common.ed25519 import public_jwk, synthetic_key
from common.jwk import b64url, jwk_thumbprint

EXAMPLE_CARD = CONTRACTS_DIR / "examples" / "agent_card.example.json"
REGISTERED = 1_790_000_000_000
REVOKED = REGISTERED + 86_400_000  # one day later


def make_card(
    agent_id: str, *key_labels: str, revoked_at: int | None = None, registered_at: int = REGISTERED
) -> dict[str, Any]:
    """A contract-valid card whose keys come from the given labels (default: one key)."""
    labels = key_labels or (f"registry test {agent_id}",)
    return {
        "card_version": 1,
        "agent_id": agent_id,
        "operator_id": "OP-900",
        "operator_name": "Synthetic Test Operator",
        "declared_framework": "browser-use",
        "keys": [public_jwk(synthetic_key(label)) for label in labels],
        "status": "active" if revoked_at is None else "revoked",
        "registered_at": registered_at,
        "revoked_at": revoked_at,
    }


def kid(card: dict[str, Any], index: int = 0) -> str:
    return card["keys"][index]["kid"]


def test_the_example_card_is_found_by_agent_and_by_key() -> None:
    example = json.loads(EXAMPLE_CARD.read_text(encoding="utf-8"))
    registry = AgentRegistry([example])
    later = example["registered_at"] + 1
    assert registry.card("A0007", later) == example
    # The RFC 8037 key's thumbprint: what a request signed by A0007 names as its keyid.
    assert registry.card_for_key("kPrK_qmxVWaYVA9wwBF6Iuo3vVzz7TxHCTwXBygrS4k", later) == example


def test_an_agent_does_not_exist_until_its_registration_has_passed() -> None:
    # The state store's rule: something that happens at T is visible only after T.
    card = make_card("A0900")
    registry = AgentRegistry([card])
    assert registry.card("A0900", REGISTERED - 1) is None
    assert registry.card("A0900", REGISTERED) is None
    assert registry.card_for_key(kid(card), REGISTERED) is None
    assert registry.card("A0900", REGISTERED + 1) == card
    assert registry.card_for_key(kid(card), REGISTERED + 1) == card


def test_a_revocation_counts_only_after_it_has_happened() -> None:
    card = make_card("A0900", revoked_at=REVOKED)
    registry = AgentRegistry([card])

    after = registry.card("A0900", REVOKED + 1)
    assert after is not None
    assert after["status"] == "revoked" and after["revoked_at"] == REVOKED

    # Before the revocation (and at its own moment) the agent was active, and the card holds no
    # hint of what is still to come: exactly the card of an agent that is never revoked.
    never_revoked = make_card("A0900")
    for moment in (REGISTERED + 1, REVOKED - 1, REVOKED):
        assert registry.card("A0900", moment) == never_revoked
        assert registry.card_for_key(kid(card), moment) == never_revoked


def test_unknown_agents_and_keys_are_none() -> None:
    registry = AgentRegistry([make_card("A0900")])
    assert registry.card("A0901", REVOKED) is None
    assert registry.card_for_key(public_jwk(synthetic_key("nobody"))["kid"], REVOKED) is None
    assert registry.card_for_key("not a key id", REVOKED) is None


def test_every_key_on_a_card_finds_its_agent() -> None:
    # Several keys on one card is how an operator rotates keys (AGENT_CARD.md).
    card = make_card("A0900", "rotation key 1", "rotation key 2")
    registry = AgentRegistry([card])
    assert registry.card_for_key(kid(card, 0), REVOKED) == card
    assert registry.card_for_key(kid(card, 1), REVOKED) == card


def test_one_card_per_agent() -> None:
    first = make_card("A0900", "first key")
    second = make_card("A0900", "second key")
    with pytest.raises(ValueError, match="two cards"):
        AgentRegistry([first, second])


def test_a_key_names_exactly_one_agent() -> None:
    # Otherwise a request signed with the key couldn't say which agent signed it.
    shared = "one key, two agents"
    with pytest.raises(ValueError, match="names exactly one agent"):
        AgentRegistry([make_card("A0900", shared), make_card("A0901", "own key", shared)])


@pytest.mark.parametrize(
    "spoil",
    [
        lambda card: card["keys"][0].update(kid=public_jwk(synthetic_key("other"))["kid"]),
        lambda card: card["keys"][0].update(d="nWGxne_9WmC6hEr0kuwsxERJxWl7MmkZcDusAxyuf2A"),
        lambda card: card.update(status="revoked"),  # revoked, but with no revocation time
        lambda card: card.pop("operator_id"),
    ],
)
def test_a_card_that_breaks_the_contract_is_refused(spoil: Any) -> None:
    card = make_card("A0900")
    spoil(card)
    with pytest.raises(ValueError, match="breaks the contract"):
        AgentRegistry([card])


def test_a_weak_key_is_refused() -> None:
    # y = 1 is a small-order point: any signature "verifies" under it. The schema can't see
    # that (it is 43 characters of base64url with a correct thumbprint), so the registry checks.
    weak = {"kty": "OKP", "crv": "Ed25519", "x": b64url(b"\x01" + b"\x00" * 31)}
    weak["kid"] = jwk_thumbprint(weak)
    card = make_card("A0900")
    card["keys"] = [weak]
    with pytest.raises(ValueError, match="weak"):
        AgentRegistry([card])


def test_nobody_can_change_the_registry_from_outside() -> None:
    card = make_card("A0900")
    registry = AgentRegistry([card])
    card["status"] = "revoked"  # the caller's dict, changed after registration
    card["keys"].clear()
    seen = registry.card("A0900", REVOKED)
    assert seen is not None and seen["status"] == "active" and len(seen["keys"]) == 1
    seen["keys"].clear()  # a card handed out, changed by whoever got it
    again = registry.card("A0900", REVOKED)
    assert again is not None and len(again["keys"]) == 1


def test_card_as_of_leaves_the_stored_card_unchanged() -> None:
    card = make_card("A0900", revoked_at=REVOKED)
    assert card_as_of(card, REGISTERED + 1)["status"] == "active"  # type: ignore[index]
    assert card["status"] == "revoked" and card["revoked_at"] == REVOKED


def test_a_registry_file_reads_back(tmp_path: Path) -> None:
    cards = [make_card("A0900"), make_card("A0901", revoked_at=REVOKED)]
    path = tmp_path / "registry.json"
    path.write_text(json.dumps(cards), encoding="utf-8")
    registry = read_registry(path)
    assert registry.card("A0900", REVOKED + 1) == cards[0]
    assert registry.card("A0901", REVOKED + 1) == cards[1]


def test_a_registry_file_must_be_a_list_of_cards(tmp_path: Path) -> None:
    path = tmp_path / "registry.json"
    path.write_text(json.dumps(make_card("A0900")), encoding="utf-8")  # one card, not a list
    with pytest.raises(ValueError, match="list of agent cards"):
        read_registry(path)


# --- Found by the 1.8 review: odd input is refused in words, never a crash ----------------------


@pytest.mark.parametrize("bad_id", [["A0900"], None, 900, {"agent_id": "A0900"}])
def test_an_id_that_is_not_text_is_unknown_not_a_crash(bad_id: Any) -> None:
    # A keyid comes from a request header (PLAN 1.9); an agent id from a mandate.
    registry = AgentRegistry([make_card("A0900")])
    assert registry.card(bad_id, REVOKED) is None
    assert registry.card_for_key(bad_id, REVOKED) is None


@pytest.mark.parametrize("bad_moment", [str(REVOKED), float(REVOKED), True, None])
def test_a_moment_is_whole_milliseconds(bad_moment: Any) -> None:
    registry = AgentRegistry([make_card("A0900")])
    with pytest.raises(ValueError, match="whole milliseconds"):
        registry.card("A0900", bad_moment)
    with pytest.raises(ValueError, match="whole milliseconds"):
        registry.card_for_key("anything", bad_moment)
    with pytest.raises(ValueError, match="whole milliseconds"):
        card_as_of(make_card("A0900"), bad_moment)


def spoil_file(text: str, how: str) -> bytes:
    """A registry file that is fine except for one thing."""
    if how == "too deep":
        return b"[" * 100_000 + b"]" * 100_000
    if how == "name used twice":
        # Read leniently, the second agent_id would win and the card would load as A0099.
        return text.replace(
            '"agent_id": "A0900"', '"agent_id": "A0900", "agent_id": "A0099"'
        ).encode()
    if how == "lone surrogate":
        return text.replace('"Synthetic Test Operator"', '"Synthetic \\ud800 Operator"').encode()
    if how == "NaN":
        return text.replace(str(REGISTERED), "NaN").encode()
    if how == "not UTF-8":
        return b"\xff\xfe" + text.encode()
    return text[:-5].encode()  # cut short: not JSON at all


@pytest.mark.parametrize(
    "how", ["too deep", "name used twice", "lone surrogate", "NaN", "not UTF-8", "cut short"]
)
def test_a_registry_file_must_be_strict_json(tmp_path: Path, how: str) -> None:
    text = json.dumps([make_card("A0900")])
    path = tmp_path / "registry.json"
    path.write_bytes(spoil_file(text, how))
    with pytest.raises(ValueError):
        read_registry(path)
