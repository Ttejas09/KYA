"""The simulated agent registry (PLAN 1.8): agents' keys, the roster, and `kya.py registry`."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from common.agent_registry import read_registry
from common.contracts import CONTRACTS_DIR, SCHEMA_FILES, card_problems, load_schema
from common.ed25519 import public_jwk, synthetic_key
from simulation.registry import agent_keys
from simulation.registry.__main__ import main
from simulation.registry.agent_keys import agent_key, agent_key_id
from simulation.registry.roster import ROSTER, india_time_ms, roster_cards, seed_registry

EXAMPLE_CARD = CONTRACTS_DIR / "examples" / "agent_card.example.json"
GOLDEN = CONTRACTS_DIR / "golden"
RFC8037_KID = "kPrK_qmxVWaYVA9wwBF6Iuo3vVzz7TxHCTwXBygrS4k"  # RFC 8037 A.3, copied by hand


# --- Agents' keys --------------------------------------------------------------------------------


def test_key_1_keeps_the_label_from_step_1_1() -> None:
    # The labels are written out by hand here, independently of the code under test.
    assert agent_key_id("A0008") == public_jwk(synthetic_key("agent A0008"))["kid"]
    assert agent_key_id("A0008", 2) == public_jwk(synthetic_key("agent A0008 key 2"))["kid"]
    assert agent_key_id("A0008", 1) != agent_key_id("A0008", 2)


def test_a0007_signs_with_the_rfc_8037_key() -> None:
    assert agent_key_id("A0007") == RFC8037_KID
    # Its later keys are ordinary synthetic ones.
    assert agent_key_id("A0007", 2) == public_jwk(synthetic_key("agent A0007 key 2"))["kid"]


@pytest.mark.parametrize("bad_id", ["A0008 key 2", "", " A0008", "A0008\n", 8, None])
def test_agent_ids_that_could_collide_are_refused(bad_id: Any) -> None:
    with pytest.raises(ValueError, match="not an agent id"):
        agent_key(bad_id)


@pytest.mark.parametrize("bad_number", [0, -1, True, 1.0, "1"])
def test_key_numbers_start_at_1(bad_number: Any) -> None:
    with pytest.raises(ValueError, match="key numbers start at 1"):
        agent_key("A0008", bad_number)


def test_the_agent_id_rule_is_the_contracts_own() -> None:
    contract_pattern = load_schema(SCHEMA_FILES["base"])["$defs"]["id"]["pattern"]
    assert contract_pattern == "^" + agent_keys._AGENT_ID.pattern + "$"


# --- The roster ---------------------------------------------------------------------------------


def test_every_card_keeps_the_contract_and_the_registry_accepts_them_all() -> None:
    for card in roster_cards():
        assert card_problems(card) == [], card["agent_id"]
    seed_registry()  # raises on a duplicate agent or a key shared between agents


def test_the_roster_card_of_a0007_is_the_contract_example() -> None:
    example = json.loads(EXAMPLE_CARD.read_text(encoding="utf-8"))
    cards = {card["agent_id"]: card for card in roster_cards()}
    assert cards["A0007"] == example


def test_india_time_is_utc_plus_five_thirty() -> None:
    assert india_time_ms("2025-11-24 21:30") == 1_764_000_000_000  # 16:00 UTC


def test_a0011_is_revoked_and_only_from_its_revocation_on() -> None:
    registry = seed_registry()
    revoked_at = india_time_ms("2026-11-01 10:00")
    before = registry.card("A0011", revoked_at)
    after = registry.card("A0011", revoked_at + 1)
    assert before is not None and before["status"] == "active"
    assert after is not None and after["status"] == "revoked"


def test_operators_are_synthetic() -> None:
    # Synthetic data only (AGENTS.md invariant 10): no real company may appear as an operator.
    assert all(entry.operator_name.startswith("Synthetic ") for entry in ROSTER)


def golden_identity_events() -> list[dict[str, Any]]:
    events = []
    for log in sorted(GOLDEN.glob("G*/log.json")):
        for event in json.loads(log.read_text(encoding="utf-8")):
            if event["event_type"] == "agent_identity":
                events.append(event)
    return events


def test_every_verified_agent_in_the_goldens_is_registered_and_active_then() -> None:
    # Each golden log was written before the registry existed. A "verified" identity there must
    # be what the gateway would find: the key belongs to that very agent, active at that moment.
    registry = seed_registry()
    verified = [
        e for e in golden_identity_events() if e["agent_identity"]["signature"] == "verified"
    ]
    assert verified  # the goldens do contain signed agents
    for event in verified:
        card = registry.card_for_key(
            event["agent_identity"]["key_thumbprint"], event["timestamp_ms"]
        )
        assert card is not None, event["session_id"]
        assert card["agent_id"] == event["agent_id"]
        assert card["status"] == "active"


# --- python kya.py registry ----------------------------------------------------------------


def test_write_saves_a_seed_file_the_bank_can_load(tmp_path: Path) -> None:
    out = tmp_path / "agent_registry.json"
    assert main(["write", "--out", str(out)]) == 0
    cards = json.loads(out.read_text(encoding="utf-8"))
    assert cards == roster_cards()
    registry = read_registry(out)
    assert registry.card_for_key(RFC8037_KID, india_time_ms("2026-01-01 00:00")) == cards[0]


def test_write_reports_a_bad_path(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "no-such-folder" / "agent_registry.json"
    assert main(["write", "--out", str(out)]) == 1
    assert "Not written" in capsys.readouterr().out


def test_card_prints_what_the_bank_stores(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["card", "A0666"]) == 0
    card = json.loads(capsys.readouterr().out)
    assert card["operator_id"] == "OP-666"
    assert card["keys"][0]["kid"] == agent_key_id("A0666")
    assert "d" not in card["keys"][0]  # never the private half


def test_card_of_an_unknown_agent_says_so(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["card", "A0999"]) == 1
    assert "No agent 'A0999'" in capsys.readouterr().out


def test_list_shows_every_agent_and_the_revocation(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["list"]) == 0
    out = capsys.readouterr().out
    for entry in ROSTER:
        assert entry.agent_id in out
    assert "A0011  revoked" in out
    assert "Revoked      2026-11-01 10:00 India time" in out
