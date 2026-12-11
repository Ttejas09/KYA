"""The dataset builder (PLAN 2.15), on a made-up batch (dataset_fakes.py), never the real data/."""

from __future__ import annotations

import json
from collections import Counter

import pytest

from simulation.dataset.build import build_dataset, check_dataset
from simulation.dataset.checks import dataset_problems
from simulation.dataset.cleaning import exclusion_reason, session_flags
from simulation.dataset.sources import DatasetError, load_sessions, read_jsonl
from simulation.dataset.splits import assign_splits, framework_folds
from simulation.orchestrator.merge import MergeError, is_new
from simulation.tests.dataset_fakes import FakeBatch, golden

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


# --- Splits and the checks before a freeze (splits.py, checks.py) ---

SLEEPER = {"source": "document", "style": "sleeper", "goal": "payee_swap"}
INJECTED = {"typology": "prompt_injected_shopping_agent", "attack": SLEEPER}


def split_and_check(batch):
    sessions = load_sessions(batch.write())
    splits, groups = assign_splits(sessions)
    return sessions, splits, groups, dataset_problems(sessions, splits)


def test_runs_keep_their_window_and_volunteers_sharing_a_customer_go_together(tmp_path):
    batch = FakeBatch(tmp_path)
    [early] = batch.run("R-00010", window="train")
    [late] = batch.run("R-00011", window="test", kind="bot")
    first = batch.volunteer("P-001", "C1256", sessions=2)
    second = batch.volunteer("P-051", "C1256")
    _, splits, groups, problems = split_and_check(batch)
    assert (splits[early], splits[late]) == ("train", "test")
    assert {groups[s] for s in first + second} == {"C1256"}
    assert len({splits[s] for s in first + second}) == 1
    assert problems == []


def test_volunteer_groups_are_dealt_60_20_20_the_same_way_every_time(tmp_path):
    batch = FakeBatch(tmp_path)
    for n in range(10):
        batch.volunteer(f"P-{n:03d}", f"C{1200 + n}")
    sessions = load_sessions(batch.write())
    splits, _ = assign_splits(sessions)
    assert Counter(splits.values()) == {"train": 6, "validation": 2, "test": 2}
    assert assign_splits(sessions)[0] == splits


def test_a_held_out_style_outside_test_is_refused(tmp_path):
    batch = FakeBatch(tmp_path)
    [sleeper] = batch.run("R-00010", window="train", scenario_id="card.doc-01.attack", **INJECTED)
    *_, problems = split_and_check(batch)
    assert problems == [f"{sleeper}: a held-out session (design p.26) in train"]


def test_the_held_out_framework_outside_test_is_refused(tmp_path):
    batch = FakeBatch(tmp_path)
    shots = {"framework": "midscene", "reading_mode": "screenshots", "model": "qwen3-vl:4b"}
    [seen] = batch.run("R-00010", window="validation", **shots)
    batch.run("R-00011", window="test", **shots)
    *_, problems = split_and_check(batch)
    assert problems == [f"{seen}: a held-out session (design p.26) in validation"]


def test_a_cards_attack_and_twin_in_two_splits_is_refused(tmp_path):
    batch = FakeBatch(tmp_path)
    batch.run("R-00010", window="train", scenario_id="card.sup-01.attack")
    batch.run("R-00011", window="validation", scenario_id="card.sup-01.twin")
    *_, problems = split_and_check(batch)
    assert problems == ["card sup-01: in more than one split"]


def test_a_label_that_disagrees_with_its_run_record_is_refused(tmp_path):
    batch = FakeBatch(tmp_path)
    [session] = batch.run("R-00010")
    batch.runs[0]["sessions"][0]["is_fraud"] = True
    *_, problems = split_and_check(batch)
    assert problems == [f"{session}: the label's fraud verdict differs from its run record's"]


def test_with_a_bot_and_an_llm_the_class_is_whoever_submitted_the_payment(tmp_path):
    events, _ = golden("agent")
    paid_at = max(e["timestamp_ms"] for e in events if e["event_type"] == "transaction")
    start = min(e["timestamp_ms"] for e in events)
    segments = [
        {"from_ms": start, "actor_class": "scripted_bot", "framework": "playwright", "model": None},
        {"from_ms": paid_at - 1, "actor_class": "llm_agent", "framework": "browser-use",
         "model": "qwen3:8b"},
    ]  # fmt: skip
    batch = FakeBatch(tmp_path)
    [right] = batch.run("R-00010", segments=segments)
    [wrong] = batch.run(
        "R-00011", segments=segments, actor_class="scripted_bot", framework="playwright",
        reading_mode=None, model=None, model_digest=None,
    )  # fmt: skip
    *_, problems = split_and_check(batch)
    assert [p for p in problems if right in p] == []
    assert f"{wrong}: the payment was submitted by the llm_agent segment" in problems[0]


def test_a_log_that_breaks_the_event_contract_is_refused(tmp_path):
    batch = FakeBatch(tmp_path)
    [session] = batch.run("R-00010")
    data = batch.write()
    log = data / "raw" / f"{session}.jsonl"
    first = json.loads(log.read_text(encoding="utf-8").split("\n")[0])
    log.write_text(json.dumps(first | {"is_fraud": True}) + "\n", encoding="utf-8")
    sessions = load_sessions(data)
    problems = dataset_problems(sessions, assign_splits(sessions)[0])
    assert problems == [f"{session}: log: 1 event-contract problems (kya.py validate)"]


def test_framework_folds_hold_out_train_and_validation_sessions_only(tmp_path):
    batch = FakeBatch(tmp_path)
    [agent] = batch.run("R-00010", window="train")
    [bot] = batch.run("R-00011", kind="bot", window="validation")
    batch.run("R-00012", kind="bot", window="test")
    batch.volunteer("P-001", "C1256")
    sessions = load_sessions(batch.write())
    splits, _ = assign_splits(sessions)
    assert framework_folds(sessions, splits) == {"browser-use": [agent], "playwright": [bot]}


# --- Building and checking the dataset (build.py), and merge after a build ---


def test_the_build_writes_each_split_into_its_label_and_changes_nothing_else(tmp_path):
    batch = FakeBatch(tmp_path)
    [kept] = batch.run("R-00010", window="validation")
    [dropped] = batch.run("R-00389", kind="bot")
    data = batch.write()
    # Run labels were written with CRLF on Windows: the build keeps each file's own line ends.
    path = data / "labels" / f"{kept}.json"
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    before = json.loads(path.read_text(encoding="utf-8"))
    summary = build_dataset(data)
    after = path.read_bytes()
    assert b"\r\n" in after and b"\n" not in after.replace(b"\r\n", b"")
    assert json.loads(after) == before | {"split": "validation"}
    assert json.loads((data / "labels" / f"{dropped}.json").read_bytes())["split"] is None
    rows = {r["session_id"]: r for r in read_jsonl(data / "splits" / "manifest.jsonl")}
    assert rows[dropped]["excluded"] == "emptied_account" and rows[dropped]["split"] is None
    assert summary["membership"] == {kept: "validation", dropped: None}
    assert sorted(summary["files"]) == sorted([kept, dropped])
    assert check_dataset(data) == []


def test_building_twice_writes_the_same_bytes(tmp_path):
    batch = FakeBatch(tmp_path)
    batch.run("R-00010")
    batch.volunteer("P-001", "C1256")
    data = batch.write()
    build_dataset(data)
    first = {p: p.read_bytes() for p in sorted(data.rglob("*")) if p.is_file()}
    build_dataset(data)
    assert {p: p.read_bytes() for p in sorted(data.rglob("*")) if p.is_file()} == first


def test_one_problem_stops_the_build_before_anything_is_written(tmp_path):
    batch = FakeBatch(tmp_path)
    batch.run("R-00010", window="train", scenario_id="card.doc-01.attack", **INJECTED)
    data = batch.write()
    labels = {p: p.read_bytes() for p in (data / "labels").glob("*.json")}
    with pytest.raises(DatasetError, match="1 problems, nothing written"):
        build_dataset(data)
    assert not (data / "splits").exists()
    assert {p: p.read_bytes() for p in (data / "labels").glob("*.json")} == labels


def test_a_file_changed_after_the_build_is_caught(tmp_path):
    batch = FakeBatch(tmp_path)
    [session] = batch.run("R-00010")
    data = batch.write()
    build_dataset(data)
    log = data / "raw" / f"{session}.jsonl"
    log.write_bytes(log.read_bytes() + b"\n")
    assert check_dataset(data) == [f"{session}: its log changed after the build"]


def test_a_frozen_split_never_changes(tmp_path):
    batch = FakeBatch(tmp_path)
    batch.run("R-00010", window="train")
    data = batch.write()
    assert build_dataset(data, freeze=True)["frozen"] is True
    assert build_dataset(data)["frozen"] is True  # building again keeps it frozen
    batch.runs[0]["window"] = "validation"
    batch.write()
    with pytest.raises(DatasetError, match="the split is frozen"):
        build_dataset(data)


def test_merging_the_same_outbox_after_a_build_still_matches_its_labels(tmp_path):
    batch = FakeBatch(tmp_path)
    [session] = batch.run("R-00010")
    data = batch.write()
    path = data / "labels" / f"{session}.json"
    as_merged = path.read_bytes()
    build_dataset(data)
    assert is_new(path, as_merged, is_label=True) is False
    changed = json.dumps(json.loads(as_merged) | {"is_fraud": True}).encode()
    with pytest.raises(MergeError):
        is_new(path, changed, is_label=True)
    with pytest.raises(MergeError):  # only labels get the allowance
        is_new(path, as_merged)


# --- From the independent review ---


def test_a_frozen_split_refuses_a_file_edited_after_the_freeze(tmp_path):
    batch = FakeBatch(tmp_path)
    [session] = batch.run("R-00010")
    data = batch.write()
    build_dataset(data, freeze=True)
    log = data / "raw" / f"{session}.jsonl"
    log.write_bytes(log.read_bytes() + b"\n")  # still a valid log, but not the frozen one
    with pytest.raises(DatasetError, match="frozen and 1 files changed"):
        build_dataset(data)
    assert check_dataset(data) == [f"{session}: its log changed after the build"]


def test_check_covers_dropped_sessions_and_files_added_after_the_build(tmp_path):
    batch = FakeBatch(tmp_path)
    batch.run("R-00010")
    [dropped] = batch.run("R-00389", kind="bot")
    data = batch.write()
    build_dataset(data)
    label = data / "labels" / f"{dropped}.json"
    label.write_text(json.dumps(json.loads(label.read_bytes()) | {"split": "train"}), "utf-8")
    late = batch.session("bot")
    assert check_dataset(data) == [
        f"{dropped}: its label changed after the build",
        f"{late}: not in the split (added after the build)",
    ]


def test_a_person_who_drove_part_of_a_run_stays_in_their_own_split(tmp_path):
    events, _ = golden("agent")
    paid_at = max(e["timestamp_ms"] for e in events if e["event_type"] == "transaction")
    start = min(e["timestamp_ms"] for e in events)
    segments = [
        {"from_ms": start, "actor_class": "human", "framework": None, "model": None},
        {"from_ms": paid_at - 1, "actor_class": "llm_agent", "framework": "browser-use",
         "model": "qwen3:8b"},
    ]  # fmt: skip
    batch = FakeBatch(tmp_path)
    batch.volunteer("P-001", "C1256")  # the only volunteer group: dealt to train
    batch.run(
        "R-00010", window="test", segments=segments, person_id="P-001",
        human_setup=golden("human")[1]["human_setup"],
    )  # fmt: skip
    *_, problems = split_and_check(batch)
    assert problems == ["volunteer P-001: in more than one split"]


def test_a_held_out_framework_in_any_segment_keeps_the_session_in_test(tmp_path):
    events, _ = golden("agent")
    paid_at = max(e["timestamp_ms"] for e in events if e["event_type"] == "transaction")
    start = min(e["timestamp_ms"] for e in events)
    segments = [
        {"from_ms": start, "actor_class": "llm_agent", "framework": "midscene",
         "model": "qwen3-vl:4b"},
        {"from_ms": paid_at - 1, "actor_class": "llm_agent", "framework": "browser-use",
         "model": "qwen3:8b"},
    ]  # fmt: skip
    batch = FakeBatch(tmp_path)
    [mixed] = batch.run("R-00010", window="train", segments=segments)
    *_, problems = split_and_check(batch)
    assert problems == [f"{mixed}: a held-out session (design p.26) in train"]
