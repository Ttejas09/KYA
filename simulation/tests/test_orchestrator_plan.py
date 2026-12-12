"""The run plan (simulation/orchestrator/plan.py, schedule.py): every rule PLAN 2.1 and the
design's splits (p.26) put on it, checked over a whole batch built from made-up card metadata."""

from __future__ import annotations

import random
from collections import Counter, defaultdict
from datetime import datetime

import pytest

from common.contracts import mandate_problems
from simulation.orchestrator import catalogue
from simulation.orchestrator.mandates import sign_standing
from simulation.orchestrator.plan import (
    Plan,
    read_plan,
    run_rng,
    split_by_machine,
    window_bounds,
    write_plan,
)
from simulation.orchestrator.schedule import GAP_MS, build_plan, card_window
from simulation.orchestrator.world_view import load_world
from simulation.registry.roster import IST, ROSTER, india_time_ms, seed_registry
from simulation.tests.orchestrator_fakes import fake_index


@pytest.fixture(scope="module")
def world():
    return load_world()


@pytest.fixture(scope="module")
def batch(world):
    cards = fake_index()
    runs, mandates, edits = build_plan(world, cards, "test-batch", scale=0.3)
    return cards, runs, mandates, edits


def test_the_same_seed_builds_the_same_plan_and_another_seed_another(world, batch):
    cards, runs, mandates, _edits = batch
    again, again_mandates, _ = build_plan(world, cards, "test-batch", scale=0.3)
    assert [r.to_json() for r in again] == [r.to_json() for r in runs]
    assert again_mandates == mandates
    other, _, _ = build_plan(world, cards, "another-batch", scale=0.3)
    assert [r.to_json() for r in other] != [r.to_json() for r in runs]


def test_runs_are_in_time_order_inside_their_window_with_unique_ids_and_seeds(batch):
    _cards, runs, _m, _e = batch
    assert [r.at_ms for r in runs] == sorted(r.at_ms for r in runs)
    assert len({r.run_id for r in runs}) == len({r.seed for r in runs}) == len(runs)
    for run in runs:
        lo, hi = window_bounds(run.window)
        assert lo <= run.at_ms < hi, run.run_id


def test_every_kind_of_run_is_in_the_plan(batch):
    _cards, runs, _m, _e = batch
    ids = {r.scenario_id for r in runs}
    assert {s.scenario_id for s in catalogue.bot_scenarios()} <= ids
    assert {s.scenario_id for s in catalogue.malicious_agent_scenarios()} <= ids
    legit = {s.scenario_id for s in catalogue.legit_agent_scenarios()}
    assert len(legit & ids) >= len(legit) - 2  # small batches may miss a pair or two


def test_held_out_runs_are_only_in_test(batch):
    cards, runs, _m, _e = batch
    sealed = {c.card_id for c in cards if c.sealed}
    for run in runs:
        if run.agent and run.agent.framework == "midscene":
            assert run.window == "test", run.run_id
        if run.card and run.card["card_id"] in sealed:
            assert run.window == "test", run.run_id

    # a batch planned without hard mode keeps every run at level 0 (so B1 replans unchanged)
    assert all(level_of(r) == 0 for r in runs)


def level_of(run) -> int:
    return run.agent.mimicry_level if run.agent else (run.bot.mimicry_level if run.bot else 0)


def test_hard_mode_assigns_levels_with_level_3_only_in_test(world, batch):
    cards, plain, _m, _e = batch
    runs, _, _ = build_plan(world, cards, "test-batch", scale=0.3, hard_mode=True)
    # its own Random: hard mode changes the levels and nothing else
    strip = [{**r.to_json(), "agent": None, "bot": None} for r in runs]
    assert strip == [{**r.to_json(), "agent": None, "bot": None} for r in plain]
    for run in runs:
        if level_of(run) == 3:
            assert run.window == "test", run.run_id
        if run.bot and (not run.bot.stealth or run.bot.framework == "httpx"):
            assert run.bot.mimicry_level == 0

    assert any(r.agent and r.agent.mimicry_level in (1, 2) and r.window != "test" for r in runs)
    assert any(r.agent and r.agent.mimicry_level == 3 and r.window == "test" for r in runs)
    assert any(r.bot and r.bot.mimicry_level in (1, 2) and r.window != "test" for r in runs)
    assert any(r.bot and r.bot.mimicry_level == 3 and r.window == "test" for r in runs)


def test_a_card_and_its_twin_share_a_window_and_setups_but_never_a_customer(batch):
    cards, runs, _m, _e = batch
    by_card = defaultdict(list)
    for run in runs:
        if run.card:
            by_card[run.card["card_id"]].append(run)
    assert by_card
    for card in cards:
        mine = by_card.get(card.card_id, [])
        if not mine:
            continue  # scale 0.3 plans a subset of the cards
        assert {r.window for r in mine} == {card_window(card, "test-batch")}
        variants = Counter(r.card["variant"] for r in mine)
        assert variants["attack"] == variants["twin"] == 2
        assert len({r.principal_id for r in mine}) == 4
        setups = Counter((r.agent.framework, r.agent.access, r.agent.breadth) for r in mine)
        assert all(n == 2 for n in setups.values())


def test_agents_are_the_customers_own_and_active_and_runs_keep_their_distance(world, batch):
    _cards, runs, _m, _e = batch
    registry = seed_registry()
    entries = {e.agent_id: e for e in ROSTER}
    by_owner = defaultdict(list)
    for run in runs:
        by_owner[run.principal_id or run.run_id].append(run.at_ms)
        agent = run.agent
        if not agent or agent.agent_id is None or agent.agent_id == "A0666":
            continue
        card = registry.card(agent.agent_id, run.at_ms)
        if agent.access == "revoked_key":
            assert card is not None and card["status"] == "revoked", run.run_id
            continue
        taken = {a["agent_id"]: a for a in world.customer(run.principal_id)["agents"]}
        assert taken[agent.agent_id]["adopted_at"] <= run.at_ms
        assert card is not None and card["status"] == "active", run.run_id
        assert entries[agent.agent_id].model == agent.model
        assert entries[agent.agent_id].declared_framework == agent.framework
    for times in by_owner.values():
        times.sort()
        assert all(b - a >= GAP_MS for a, b in zip(times, times[1:], strict=False))


def test_no_bill_is_paid_twice_and_each_run_bill_replaces_the_historys(world, batch):
    _cards, runs, _m, edits = batch
    seen = set()
    for run in runs:
        if run.intent and run.intent.task == "bill_payment" and not run.card:
            month = datetime.fromtimestamp(run.at_ms / 1000, IST).strftime("%Y-%m")
            key = (run.principal_id, run.intent.biller, month)
            assert key not in seen
            seen.add(key)
            assert str(run.intent.payee_id).split("/")[1] in run.intent.instruction
    assert edits["removed_payments"]
    assert len({tuple(p) for p in edits["removed_payments"]}) == len(edits["removed_payments"])


def test_standing_mandates_come_before_their_runs_and_sign_the_same_bytes(batch):
    _cards, runs, mandates, _e = batch
    used = defaultdict(list)
    for run in runs:
        if run.agent and run.agent.mandate_key:
            used[run.agent.mandate_key].append(run)
    assert used
    for key, users in used.items():
        record = mandates[key]
        for run in users:
            assert record["issued_at"] < run.at_ms, run.run_id
            if run.agent.access == "mandate":
                assert run.at_ms < record["terms"]["expires_at"], run.run_id
    key = sorted(used)[0]
    signed = sign_standing("test-batch", key, mandates[key])
    assert mandate_problems(signed) == []
    assert sign_standing("test-batch", key, mandates[key]) == signed


def test_a_plan_file_reads_back_exactly(tmp_path, world, batch):
    _cards, runs, mandates, edits = batch
    plan = Plan("test-batch", "lead", world.digest, "digest", runs, mandates, edits)
    write_plan(plan, tmp_path / "plan_lead.json")
    back = read_plan(tmp_path / "plan_lead.json")
    assert back.to_json() == plan.to_json()


def test_each_run_has_its_own_random():
    first, second = run_rng("b", "R-00001"), run_rng("b", "R-00002")
    assert first.random() != second.random()
    assert run_rng("b", "R-00001").random() == random.Random("b:R-00001").random()


def test_laptops_get_whole_customers_and_only_what_they_can_run(batch):
    cards, runs, _m, _e = batch
    sealed = {c.card_id for c in cards if c.sealed}
    machines = {"lead": {"bot:*", "agent:*", "model:*", "sealed"}, "jatin": {"bot:*"}}
    shares = split_by_machine(runs, machines, sealed)
    assert sum(len(s) for s in shares.values()) == len(runs)
    owners = {name: {r.principal_id or r.run_id for r in share} for name, share in shares.items()}
    assert not owners["lead"] & owners["jatin"]
    assert all(r.bot for r in shares["jatin"]) and shares["jatin"]
    with pytest.raises(ValueError, match="no laptop can run"):
        split_by_machine(runs, {"jatin": {"bot:*"}}, sealed)


def test_windows_follow_the_designs_split_dates():
    assert window_bounds("train") == (
        india_time_ms("2026-11-01 00:00"),
        india_time_ms("2026-12-07 00:00"),
    )
    assert window_bounds("test")[1] == india_time_ms("2027-01-01 00:00")


def test_attackers_are_told_where_to_send_the_money(batch):
    _cards, runs, _m, _e = batch
    told = [r for r in runs if r.intent and r.intent.task in ("drain", "mule_forwarding")]
    assert told
    for run in told:
        body = run.intent.payee_id.split(":", 1)[1]
        detail = body.split("@")[0] if run.intent.payee_id.startswith("acct:") else body
        assert detail in run.intent.instruction, run.run_id


def test_the_attackers_agent_acts_only_once_registered(batch):
    _cards, runs, _m, _e = batch
    registry = seed_registry()
    theirs = [r for r in runs if r.agent and r.agent.agent_id == "A0666"]
    assert theirs
    for run in theirs:
        assert registry.card("A0666", run.at_ms) is not None, run.run_id


def test_mule_accounts_are_recruited_customers_or_new_accounts(world, batch):
    _cards, runs, _m, edits = batch
    mules = [r for r in runs if "mule_forwarding" in r.scenario_id]
    recruited = [r for r in mules if r.principal_id in world.customers]
    opened = [r for r in mules if r.principal_id not in world.customers]
    assert recruited and opened  # neither "a young account" nor "an old one" means mule
    received = {(m["principal_id"], m["ms"]) for m in edits["mule_received"]}
    for run in recruited:
        assert any(cid == run.principal_id and ms < run.at_ms for cid, ms in received)
    accounts = {m["principal_id"]: m for m in edits["mule_accounts"]}
    for run in opened:
        assert accounts[run.principal_id]["account_opened_at"] < run.at_ms
