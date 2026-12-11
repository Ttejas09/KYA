"""The runner's two switches from the lead (2026-12-11; decisions/agents-on-claude-haiku.md):
`--agent-model` (the model page-code and accessibility runs really use) and `--agent-share`
(only that share of the agent runs not yet done). The plan file never changes, so runs already
done stay done. A few runs go through a real bank with the stand-in agent; the rest is unit-sized.
"""

from __future__ import annotations

import dataclasses
import json
from collections import Counter

import pytest

from simulation.orchestrator.plan import Plan, write_plan
from simulation.orchestrator.runner import Runner
from simulation.orchestrator.schedule import build_plan
from simulation.orchestrator.world_view import load_world
from simulation.tests.test_orchestrator_runner import NO_CARDS, stub_adapter

HAIKU = "claude-haiku-5-5"


@pytest.fixture(scope="module")
def world():
    return load_world()


@pytest.fixture(scope="module")
def plan_parts(world):
    return build_plan(world, [], "switches-test")


def write(world, plan_parts, runs, tmp_path):
    _all, mandates, edits = plan_parts
    write_plan(
        Plan("switches-test", "test", world.digest, "", runs, mandates, edits),
        tmp_path / "plan.json",
    )
    return tmp_path / "plan.json"


def two_runs_of_one_customer(plan_parts, frameworks=("browser-use", "playwright-mcp-loop")):
    legit = [
        r for r in plan_parts[0]
        if r.scenario_id.startswith("agent.legit") and r.agent.framework in frameworks
    ]  # fmt: skip
    owner = next(cid for cid, n in Counter(r.principal_id for r in legit).items() if n >= 2)
    return [r for r in legit if r.principal_id == owner][:2]


def test_the_model_switch_reaches_the_job_and_the_label(world, plan_parts, tmp_path, monkeypatch):
    mine = two_runs_of_one_customer(plan_parts)
    plan = write(world, plan_parts, mine, tmp_path)
    monkeypatch.setenv("KYA_HASH_SALT", "test-salt-not-secret")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    out = tmp_path / "out"
    runner = Runner(plan, out, world=world, adapter=stub_adapter(tmp_path, {}),
                    agent_model=HAIKU, **NO_CARDS(tmp_path))  # fmt: skip
    assert runner.run() == {"done": 2}
    for run in mine:
        job = json.loads((out / "runs" / run.run_id / "job.json").read_text(encoding="utf-8"))
        assert job["model"] == HAIKU
        labels = list((out / "runs" / run.run_id / "labels").glob("*.json"))
        assert labels and all(json.loads(p.read_text())["model"] == HAIKU for p in labels)
    note = runner.machine_note()
    assert (note["agent_model"], note["agent_share"]) == (HAIKU, 1.0)


def test_screenshot_runs_and_bots_keep_what_the_plan_says(world, plan_parts, tmp_path):
    runs = plan_parts[0]
    plan = write(world, plan_parts, runs[:1], tmp_path)
    runner = Runner(plan, tmp_path / "out", world=world, agent_model=HAIKU, **NO_CARDS(tmp_path))
    screenshot = next(r for r in runs if r.agent and r.agent.framework == "midscene")
    bot = next(r for r in runs if r.bot)
    page_code = next(r for r in runs if r.agent and r.agent.framework == "browser-use")
    assert runner.as_run(screenshot) is screenshot and runner.as_run(bot) is bot
    swapped = runner.as_run(page_code)
    assert swapped.agent.model == HAIKU and page_code.agent.model != HAIKU  # plan untouched


def test_the_screenshot_switch_swaps_only_screenshot_runs(world, plan_parts, tmp_path):
    """--screenshot-model (the lead, 2026-12-11): Qwen3-VL 8B doesn't fit the laptop's 8 GB GPU,
    so its requests ran past Midscene's limit, and the plain 4B tag always thinks, so its answers
    came back with no action; the Instruct tag has no thinking."""
    runs = plan_parts[0]
    plan = write(world, plan_parts, runs[:1], tmp_path)
    small = "qwen3-vl:4b-instruct"
    runner = Runner(plan, tmp_path / "out", world=world, agent_model=HAIKU,
                    screenshot_model=small, **NO_CARDS(tmp_path))  # fmt: skip
    screenshot = next(r for r in runs if r.agent and r.agent.framework == "midscene")
    page_code = next(r for r in runs if r.agent and r.agent.framework == "browser-use")
    bot = next(r for r in runs if r.bot)
    assert runner.as_run(screenshot).agent.model == small
    assert runner.as_run(page_code).agent.model == HAIKU
    assert runner.as_run(bot) is bot
    assert runner.machine_note()["screenshot_model"] == small


def test_the_share_keeps_about_half_the_agents_every_bot_and_whole_cards(
    world, plan_parts, tmp_path
):
    runs = plan_parts[0]
    plan = write(world, plan_parts, runs[:1], tmp_path)
    runner = Runner(plan, tmp_path / "out", world=world, agent_share=0.5, **NO_CARDS(tmp_path))
    assert all(runner.kept(r) for r in runs if r.bot)
    agents = [r for r in runs if r.agent]
    share = sum(runner.kept(r) for r in agents) / len(agents)
    assert 0.4 < share < 0.6, share
    # A card's four runs (attack and twin, two setups) share one coin, on any laptop.
    for n in range(20):
        variants = [
            dataclasses.replace(agents[k], card={"card_id": f"XX-{n:02d}", "variant": v})
            for k, v in ((0, "attack"), (1, "twin"), (2, "attack"), (3, "twin"))
        ]
        assert len({runner.kept(r) for r in variants}) == 1


def test_skipped_runs_hold_nothing_up_and_done_runs_stay_done(
    world, plan_parts, tmp_path, monkeypatch
):
    mine = two_runs_of_one_customer(plan_parts)
    plan = write(world, plan_parts, mine, tmp_path)
    monkeypatch.setenv("KYA_HASH_SALT", "test-salt-not-secret")
    out, adapter = tmp_path / "out", stub_adapter(tmp_path, {})
    skip_first = lambda self, run: run.run_id != mine[0].run_id  # noqa: E731
    monkeypatch.setattr(Runner, "kept", skip_first)
    counts = Runner(plan, out, world=world, adapter=adapter, **NO_CARDS(tmp_path)).run()
    assert counts == {"skipped": 1, "done": 1}  # the customer's later run still ran
    monkeypatch.setattr(Runner, "kept", lambda self, run: False)
    again = Runner(plan, out, world=world, adapter=adapter, **NO_CARDS(tmp_path)).run()
    assert again == {"skipped": 1}  # the run already done is never undone


def test_claude_agents_need_the_key_before_any_run(world, plan_parts, tmp_path, monkeypatch):
    plan = write(world, plan_parts, two_runs_of_one_customer(plan_parts), tmp_path)
    monkeypatch.setenv("KYA_HASH_SALT", "test-salt-not-secret")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    runner = Runner(plan, tmp_path / "out", world=world, agent_model=HAIKU, **NO_CARDS(tmp_path))
    with pytest.raises(SystemExit, match="ANTHROPIC_API_KEY"):
        runner.run()
    assert not (tmp_path / "out" / "runs").exists()


@pytest.mark.parametrize("share", [0.0, -0.5, 1.5])
def test_a_share_outside_zero_to_one_is_refused(world, plan_parts, tmp_path, share):
    plan = write(world, plan_parts, plan_parts[0][:1], tmp_path)
    with pytest.raises(ValueError):
        Runner(plan, tmp_path / "out", world=world, agent_share=share, **NO_CARDS(tmp_path))
