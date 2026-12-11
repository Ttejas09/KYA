"""The fitted generator (PLAN 3.20): copies of train sessions, train only, true to their parents.

Every test runs on a made-up batch (dataset_fakes.FakeBatch, copies of golden sessions) with a
made-up world, never on the real data/.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from common.contracts import read_log
from simulation.dataset.build import build_dataset, check_dataset
from simulation.dataset.sources import DatasetError
from simulation.generator.copies import MIN_GAP_MS, generate
from simulation.generator.pace import FLOOR_MS, rescale, retime
from simulation.tests.dataset_fakes import FakeBatch

ROOT = Path(__file__).resolve().parents[2]


def world(data: Path, customers: list[dict] | None = None, history: list[dict] | None = None):
    """A made-up world: the files the generator reads for each customer's moments."""
    state = data / "state"
    (state / "world").mkdir(parents=True, exist_ok=True)
    (state / "world" / "customers.json").write_text(json.dumps(customers or []), "utf-8")
    people = {"people": [], "shops": [], "billers": []}
    (state / "world" / "payees.json").write_text(json.dumps(people), "utf-8")
    lines = "".join(json.dumps(h) + "\n" for h in history or [])
    (state / "world" / "history.jsonl").write_text(lines, "utf-8")
    shutil.copy(ROOT / "data" / "state" / "agent_registry.json", state / "agent_registry.json")


def customer(pid: str, device_added_at: int) -> dict:
    return {
        "principal_id": pid,
        "upi_id": f"upi:{pid.lower()}@upifake",
        "account": "acct:123456789012@FAKE0000001",
        "account_opened_at": 1_700_000_000_000,
        "devices": [{"added_at": device_added_at, "revoked_at": None}],
        "payees": [],
        "billers": [],
    }


def batch(tmp_path: Path) -> tuple[FakeBatch, dict[str, list[str]]]:
    fake = FakeBatch(tmp_path)
    ids = {
        "agent": fake.run("R-00001", "agent"),
        "card": fake.run(
            "R-00002", "agent", scenario_id="card.fake-01.attack", typology="legitimate"
        ),
        "bot": fake.run("R-00003", "bot", scenario_id="bot.mule_forwarding", actor_out=None),
        "later": fake.run("R-00004", "bot", window="validation", scenario_id="bot.mule_forwarding"),
        "human": fake.volunteer("P-100", "C1001"),
    }
    return fake, ids


def copies_of(data: Path) -> list[dict]:
    rows = (data / "generated" / "copies.jsonl").read_text("utf-8").split("\n")
    return [json.loads(line) for line in rows if line]


def test_the_machinery_share_of_a_gap_never_changes():
    assert rescale(12, 3.0) == 12
    assert rescale(FLOOR_MS + 100, 2.0) == FLOOR_MS + 200
    assert retime([0, 5, 5, 1_000], 1.0, __import__("random").Random(1))[:3] == [0, 5, 5]


def test_train_sessions_get_two_copies_and_card_runs_four(tmp_path):
    fake, ids = batch(tmp_path)
    data = fake.write()
    world(data)
    summary = generate(data)
    parents = [r["parent_session_id"] for r in copies_of(data)]
    assert parents.count(ids["agent"][0]) == 2
    assert parents.count(ids["card"][0]) == 4
    assert parents.count(ids["bot"][0]) == 2
    assert parents.count(ids["human"][0]) == 2
    assert ids["later"][0] not in parents  # validation sessions are never copied
    assert summary["copies"] == 10


def test_a_copy_is_its_parent_moved_earlier_in_the_same_order(tmp_path):
    fake, ids = batch(tmp_path)
    data = fake.write()
    world(data)
    generate(data)
    for row in copies_of(data):
        copy_log = read_log(data / "generated" / "raw" / f"{row['session_id']}.jsonl")
        parent = read_log(data / "raw" / f"{row['parent_session_id']}.jsonl")
        assert [(e["event_id"], e["event_type"]) for e in copy_log] == [
            (e["event_id"], e["event_type"]) for e in parent
        ]
        assert {e["session_id"] for e in copy_log} == {row["session_id"]}
        times = [e["timestamp_ms"] for e in copy_log]
        assert times == sorted(times)
        assert times[-1] <= parent[0]["timestamp_ms"] - MIN_GAP_MS
        label = json.loads(
            (data / "generated" / "labels" / f"{row['session_id']}.json").read_text("utf-8")
        )
        assert (label["origin"], label["split"]) == ("fitted_generator", "train")
        assert label["segments"][0]["from_ms"] <= times[0]


def test_copies_never_cross_a_change_to_their_customer(tmp_path):
    fake, ids = batch(tmp_path)
    data = fake.write()
    parent = read_log(data / "raw" / f"{ids['agent'][0]}.jsonl")
    # A new phone key 15 s before the parent: room for no copy (each needs 10 s gaps around it).
    world(data, [customer("C0101", parent[0]["timestamp_ms"] - 15_000)])
    summary = generate(data)
    parents = [r["parent_session_id"] for r in copies_of(data)]
    assert ids["agent"][0] not in parents
    assert summary["copies_without_room"] >= 2


def test_a_change_while_the_parent_ran_stops_its_copies(tmp_path):
    fake, ids = batch(tmp_path)
    data = fake.write()
    parent = read_log(data / "raw" / f"{ids['bot'][0]}.jsonl")
    during = parent[0]["timestamp_ms"] + 5
    history = [{"principal_id": "C0901", "start_ms": during - 1, "end_ms": during}]
    world(data, history=history)
    summary = generate(data)
    assert ids["bot"][0] not in [r["parent_session_id"] for r in copies_of(data)]
    assert summary["units_not_copied"] == {"a fact about it changed while it ran": 1}


def test_generating_twice_writes_the_same_bytes(tmp_path):
    fake, _ = batch(tmp_path)
    data = fake.write()
    world(data)
    generate(data)
    first = {p.name: p.read_bytes() for p in (data / "generated").rglob("*") if p.is_file()}
    generate(data)
    second = {p.name: p.read_bytes() for p in (data / "generated").rglob("*") if p.is_file()}
    assert first == second


def test_the_build_takes_copies_into_train_and_checks_them(tmp_path):
    fake, _ = batch(tmp_path)
    data = fake.write()
    world(data)
    generate(data)
    summary = build_dataset(data)
    copies = copies_of(data)
    assert all(summary["membership"][r["session_id"]] == "train" for r in copies)
    assert sum(summary["generated"].values()) == len(copies)
    assert sum(sum(t.values()) for t in summary["counts"].values()) == 5  # real only
    assert check_dataset(data) == []
    edited = data / "generated" / "raw" / f"{copies[0]['session_id']}.jsonl"
    edited.write_text(edited.read_text("utf-8") + "\n", "utf-8")
    assert check_dataset(data) == [f"{copies[0]['session_id']}: its log changed after the build"]


def test_a_copy_whose_label_strays_from_its_parent_is_refused(tmp_path):
    fake, _ = batch(tmp_path)
    data = fake.write()
    world(data)
    generate(data)
    path = data / "generated" / "labels" / f"{copies_of(data)[0]['session_id']}.json"
    label = json.loads(path.read_text("utf-8"))
    path.write_text(json.dumps(label | {"is_fraud": not label["is_fraud"]}, indent=1), "utf-8")
    with pytest.raises(DatasetError, match="differs from its parent"):
        build_dataset(data)


def test_a_copy_missing_one_of_its_parents_events_is_refused(tmp_path):
    fake, _ = batch(tmp_path)
    data = fake.write()
    world(data)
    generate(data)
    path = data / "generated" / "raw" / f"{copies_of(data)[0]['session_id']}.jsonl"
    lines = [line for line in path.read_text("utf-8").split("\n") if line]
    path.write_text("\n".join(lines[:-1]) + "\n", "utf-8")
    with pytest.raises(DatasetError, match="parent's events"):
        build_dataset(data)


def test_copies_of_a_validation_parent_are_refused(tmp_path):
    fake, ids = batch(tmp_path)
    data = fake.write()
    world(data)
    generate(data)
    rows = copies_of(data)
    rows[0]["parent_session_id"] = ids["later"][0]
    (data / "generated" / "copies.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in rows), "utf-8"
    )
    with pytest.raises(DatasetError, match="not a kept train session"):
        build_dataset(data)


def rewrite_copy(data: Path, change) -> None:
    """Apply `change` to every event of the first copy's log."""
    path = data / "generated" / "raw" / f"{copies_of(data)[0]['session_id']}.jsonl"
    events = [json.loads(line) for line in path.read_text("utf-8").split("\n") if line]
    path.write_text("".join(json.dumps(change(e)) + "\n" for e in events), "utf-8")


def test_a_copy_moved_after_its_parent_is_refused(tmp_path):
    fake, _ = batch(tmp_path)
    data = fake.write()
    world(data)
    generate(data)
    forty_days = 40 * 86_400_000
    rewrite_copy(data, lambda e: e | {"timestamp_ms": e["timestamp_ms"] + forty_days})
    with pytest.raises(DatasetError, match="before its parent starts"):
        build_dataset(data)


def test_a_copy_whose_payment_was_edited_is_refused(tmp_path):
    fake, ids = batch(tmp_path)
    data = fake.write()
    world(data)
    generate(data)

    def inflate(event):
        if event["event_type"] == "transaction":
            event["transaction"]["amount"] *= 7
        return event

    rewrite_copy(data, inflate)
    with pytest.raises(DatasetError, match="other than its parent's events"):
        build_dataset(data)


def test_generate_refuses_once_the_split_is_frozen(tmp_path):
    fake, _ = batch(tmp_path)
    data = fake.write()
    world(data)
    generate(data)
    build_dataset(data, freeze=True)
    before = sorted(p.name for p in (data / "generated" / "raw").iterdir())
    with pytest.raises(DatasetError, match="frozen"):
        generate(data)
    assert sorted(p.name for p in (data / "generated" / "raw").iterdir()) == before
