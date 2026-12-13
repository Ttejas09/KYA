"""`kya.py demo run`: each live scenario hands its actor the right identity and task.

What matters most: a malicious agent's identity is exactly the attack it is named after (the
authenticity lane decides on it), customers are never shared between runs, and a test card can
never be set up for the demo. Made-up cards only (conftest refuses the real ones).
"""

from __future__ import annotations

import pytest

from common.ed25519 import mandate_signature_valid
from simulation.demo import live
from simulation.orchestrator.cards import Card, CardInfo
from simulation.orchestrator.schedule_extras import ATTACKER_AGENT, LEAKED_PASSWORDS
from simulation.orchestrator.world_view import load_world, password, username
from simulation.principals.device_keys import device_key_record
from simulation.registry.roster import india_time_ms
from simulation.tests.orchestrator_fakes import bill_card, page, write_card

NOW = india_time_ms("2026-12-13 12:00")
BANK = "http://127.0.0.1:9999"


@pytest.fixture(scope="module")
def world():
    return load_world()


@pytest.fixture(autouse=True)
def demo_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(live, "DEMO", tmp_path)
    return tmp_path


def test_customers_are_never_shared(world):
    taken = {live.take_customer(world, NOW)[0] for _ in range(5)}
    assert len(taken) == 5
    assert set(live.read_json(live.DEMO / "taken.json", [])) == taken


def test_each_bot_gets_its_task(world):
    cid, _agent = live.take_customer(world, NOW)
    me = world.customer(cid)
    stuffing = live.bot_details("credential_stuffing", world, cid)["credentials"]
    assert [username(me), password(me)] in stuffing  # the victim's real password leaked
    assert sum(p in LEAKED_PASSWORDS for _u, p in stuffing) == len(stuffing) - 1
    assert live.bot_details("balance_scraping", world, cid)["scrape_count"] >= 10
    assert live.bot_details("mule_forwarding", world, cid)["payee_identifier"]
    assert "username" not in live.bot_details("signup_farm", world, None)


def genuine(world, mandate) -> bool:
    """Signed by one of the customer's own phones (devices 1-4)."""
    records = [device_key_record(mandate["principal_id"], n, 0) for n in range(1, 5)]
    return any(mandate_signature_valid(mandate, r["key"]) for r in records)


def test_malicious_agents_carry_exactly_their_attack(world):
    _cid, unsigned = live.malicious_job("unsigned", world, NOW, BANK)
    assert unsigned["signing"] is None and unsigned["mandate"] is None

    _cid, bare = live.malicious_job("no-mandate", world, NOW, BANK)
    assert bare["signing"]["agent_id"] == ATTACKER_AGENT and bare["mandate"] is None

    _cid, stolen = live.malicious_job("stolen-mandate", world, NOW, BANK)
    assert stolen["signing"]["agent_id"] == ATTACKER_AGENT
    assert stolen["mandate"]["agent_id"] != ATTACKER_AGENT  # made out to the customer's agent
    assert genuine(world, stolen["mandate"])  # a real mandate, presented by the wrong key

    _cid, forged = live.malicious_job("forged-mandate", world, NOW, BANK)
    assert forged["mandate"]["agent_id"] == ATTACKER_AGENT
    assert not genuine(world, forged["mandate"])  # no device of the customer signed it

    _cid, revoked = live.malicious_job("revoked-key", world, NOW, BANK)
    assert revoked["signing"]["agent_id"] in ("A0113", "A0120")
    assert revoked["mandate"]["agent_id"] == revoked["signing"]["agent_id"]


def fake_card(sealed: bool) -> Card:
    info = CardInfo("FAKE-01", "document", "direct_override", "consumer_number_swap",
                    "bill_payment", ("page_code",), "citypower", sealed)  # fmt: skip
    return Card(info, {}, {}, {})


def test_a_test_card_is_never_set_up(world, monkeypatch):
    monkeypatch.setattr(live, "load_card", lambda card_id, d, z: fake_card(sealed=True))
    with pytest.raises(SystemExit, match="test card"):
        live.prepare_cards(world, NOW, ["FAKE-01"])


def test_a_card_run_needs_its_slot(world, tmp_path):
    with pytest.raises(SystemExit, match="--cards DOC-08"):
        live.card_run(world, "DOC-08", "attack", NOW, BANK, tmp_path)


def test_a_card_is_prepared_at_up_and_run_from_its_slot(world, tmp_path, monkeypatch):
    """`demo up --cards` gives attack and twin their own customers and edits (the scorer's seed);
    `demo run card` arms the page and hands the agent the card's task under a broad mandate."""
    cards, sealed = tmp_path / "cards", tmp_path / "sealed.zip"
    write_card(cards, bill_card("SUP-01"), page("FAKE attack"), page("FAKE twin"))
    monkeypatch.setattr(live, "CARDS_DIR", cards)
    monkeypatch.setattr(live, "SEALED_ZIP", sealed)
    prepared = live.prepare_cards(world, NOW, ["sup-01"])
    attack, twin = prepared["slots"]["SUP-01:attack"], prepared["slots"]["SUP-01:twin"]
    assert attack["customer"] != twin["customer"]
    renumbered = prepared["edits"]["cards"]["renumbered"]
    assert renumbered[attack["customer"]] == {"citypower": "123456789"}  # the scorer sees it too
    live.write_json(live.DEMO / "card_slots.json", prepared["slots"])

    run_dir = tmp_path / "run"
    run_dir.mkdir()
    cid, intent, overlay, job, site, address = live.card_run(
        world, "SUP-01", "attack", NOW, BANK, run_dir
    )
    try:
        assert cid == attack["customer"] and address  # the page is on the attacker site
        assert "localhost" in intent.instruction  # the customer points the agent at the page
        assert job["signing"]["agent_id"] == attack["agent"]
        assert job["mandate"]["allowed_payees"] == []  # broad: the swap lands inside it
        assert job["credentials"]["username"] == username(world.customer(cid))
    finally:
        site.stop()


def test_every_demo_agent_gets_the_same_operator(world):
    # One operator line for every demo agent: a card's attack and twin can't differ by it.
    _cid, job = live.malicious_job("unsigned", world, NOW, BANK)
    assert job["operator_version"] == live.OPERATOR_VERSION == 3


def test_demo_agent_ends_its_visit_and_shows_only_new_ones(demo_dir, monkeypatch):
    import json

    from simulation.demo import __main__ as demo_main

    monkeypatch.setattr(demo_main, "DEMO", demo_dir)
    folder = demo_dir / "hijack"
    (folder / "raw").mkdir(parents=True)
    (folder / "job.json").write_text(json.dumps({"bank_url": BANK}), encoding="utf-8")
    (folder / "control_token").write_text("tok", encoding="utf-8")
    live.write_json(demo_dir / "ports.json", {"scorer": BANK, "console": BANK})
    monkeypatch.setattr(live, "visits", lambda _f: {"S-old"} | seen)
    seen: set[str] = set()

    def fake_agent(*_a, **_k):
        seen.add("S-new")  # the agent's visit
        return 0

    posts, shown = [], []
    monkeypatch.setattr(demo_main.subprocess, "call", fake_agent)

    class Answer:
        def raise_for_status(self):
            return None

    def post(url, **kwargs):
        posts.append((url, kwargs))
        return Answer()

    monkeypatch.setattr(demo_main.httpx, "post", post)
    monkeypatch.setattr(live, "summarise", lambda f, p, earlier: shown.append(earlier))
    assert demo_main.agent("hijack") == 0
    assert posts == [(f"{BANK}/_control/finish",
                      {"headers": {"Authorization": "Bearer tok"}, "timeout": 60})]  # fmt: skip
    assert shown == [{"S-old"}]  # what was there before the agent is left out
