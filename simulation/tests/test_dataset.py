"""The dataset builder (PLAN 2.15), on a made-up batch (dataset_fakes.py), never the real data/."""

from __future__ import annotations

import pytest

from simulation.dataset.cleaning import exclusion_reason, session_flags
from simulation.dataset.sources import DatasetError, load_sessions
from simulation.tests.dataset_fakes import FakeBatch

NESTED = "pydantic: 1 validation errors for AgentOutput\n  input_value={'AgentOutput': {'x': 1}}\n"
HAIKU = "claude-haiku-5-5"


def by_id(sessions):
    return {s.session_id: s for s in sessions}


def test_a_run_session_carries_its_window_card_and_verdict(tmp_path):
    batch = FakeBatch(tmp_path)
    [attack] = batch.run("R-00010", window="validation", scenario_id="card.sup-01.attack")
    [bot] = batch.run("R-00011", kind="bot", scenario_id="bot.mule_forwarding.httpx.naive")
    [visit] = batch.volunteer("P-001", "C1256")
    sessions = by_id(load_sessions(batch.write()))
    assert sessions[attack].run_id == "R-00010"
    assert sessions[attack].window == "validation"
    assert sessions[attack].card_id == "sup-01"
    assert sessions[bot].card_id is None and sessions[bot].run_is_fraud is True
    assert sessions[visit].run_id is None and sessions[visit].customer_id == "C1256"


def test_a_log_without_a_label_stops_the_build(tmp_path):
    batch = FakeBatch(tmp_path)
    [session] = batch.run("R-00010")
    data = batch.write()
    (data / "labels" / f"{session}.json").unlink()
    with pytest.raises(DatasetError, match=session):
        load_sessions(data)


def test_a_session_in_no_run_and_no_visit_stops_the_build(tmp_path):
    batch = FakeBatch(tmp_path)
    orphan = batch.session("bot")
    with pytest.raises(DatasetError, match=f"{orphan}: in no run record"):
        load_sessions(batch.write())


def test_a_session_listed_twice_stops_the_build(tmp_path):
    batch = FakeBatch(tmp_path)
    [session] = batch.run("R-00010")
    batch.runs.append(dict(batch.runs[0], run_id="R-00011"))
    with pytest.raises(DatasetError, match=f"{session}: listed twice"):
        load_sessions(batch.write())


def test_an_agent_run_without_its_output_stops_the_build(tmp_path):
    batch = FakeBatch(tmp_path)
    batch.run("R-00010", actor_out=None)
    with pytest.raises(DatasetError, match="R-00010: the agent's actor.out is missing"):
        load_sessions(batch.write())


def test_the_operator_version_comes_from_the_adapters_first_line(tmp_path):
    batch = FakeBatch(tmp_path)
    [v2] = batch.run("R-00010", model=HAIKU, actor_out="operator version 2\nstep 1\n")
    [v1] = batch.run("R-00011", model=HAIKU, actor_out="step 1\n")
    [local] = batch.run("R-00012", model="qwen3:4b", actor_out="operator version 2\n")
    # A page that says "operator version 2" far down the output doesn't make a run version 2.
    [quoted] = batch.run("R-00013", model=HAIKU, actor_out="a\nb\nc\nd\ne\noperator version 2\n")
    sessions = by_id(load_sessions(batch.write()))
    assert sessions[v2].operator_version == "2"
    assert sessions[v1].operator_version == "1"
    assert sessions[local].operator_version is None
    assert sessions[quoted].operator_version == "1"


def test_only_browser_use_runs_can_carry_the_nested_reply_bug(tmp_path):
    batch = FakeBatch(tmp_path)
    [page_code] = batch.run("R-00010", actor_out=NESTED)
    [other] = batch.run(
        "R-00011",
        framework="playwright-mcp-loop",
        reading_mode="accessibility_tree",
        actor_out=NESTED,
    )
    sessions = by_id(load_sessions(batch.write()))
    assert sessions[page_code].nested_reply_rejected
    assert not sessions[other].nested_reply_rejected


def test_bots_and_volunteers_need_no_actor_output(tmp_path):
    batch = FakeBatch(tmp_path)
    batch.run("R-00010", kind="bot", actor_out=None)
    batch.volunteer("P-001", "C1256")
    assert len(load_sessions(batch.write())) == 2


def test_emptied_accounts_and_agents_that_died_of_the_bug_are_dropped(tmp_path):
    batch = FakeBatch(tmp_path)
    [emptied] = batch.run("R-00389", kind="bot")
    [died] = batch.run("R-00500", actor_out=NESTED, completed=False)
    [survived] = batch.run("R-00501", actor_out=NESTED, completed=True)
    [failed_cleanly] = batch.run("R-00502", completed=False)
    sessions = by_id(load_sessions(batch.write()))
    assert exclusion_reason(sessions[emptied]) == "emptied_account"
    assert exclusion_reason(sessions[died]) == "adapter_bug_died"
    # Finished despite the bug: kept and flagged. Failed for another reason: kept as it is.
    assert exclusion_reason(sessions[survived]) is None
    assert session_flags(sessions[survived]) == ["adapter_bug_completed"]
    assert exclusion_reason(sessions[failed_cleanly]) is None
    assert session_flags(sessions[failed_cleanly]) == []
