"""The submission archive holds what reproduction reads, and leaves card-bearing files out."""

import zipfile

import pytest

from simulation.dataset.pack import pack_dataset


def make_data(root):
    files = [
        "raw/S-1.jsonl",
        "labels/S-1.json",
        "labels/humans/sessions.jsonl",
        "labels/humans/people.json",
        "labels/humans/work/HS-1/sheet.txt",
        "splits/SPLITS.json",
        "generated/raw/S-2.jsonl",
        "runs.jsonl",
        "state/run_world.json",
        "state/journal.jsonl",
        "runs/lap/runs/R-00001/actor.out",
        "runs/lap/runs/R-00001/bank_seed.json",
        "runs/lap/runs/R-00001/job.json",
        "plans/plan_lap.json",
        "DATASET_CARD.md",
    ]
    for name in files:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")


def test_the_archive_holds_what_reproduction_reads_and_nothing_card_bearing(tmp_path):
    data = tmp_path / "data"
    make_data(data)
    summary = pack_dataset(data, tmp_path / "out.zip")
    names = set(zipfile.ZipFile(tmp_path / "out.zip").namelist())
    assert "data/runs/lap/runs/R-00001/actor.out" in names
    assert "data/generated/raw/S-2.jsonl" in names and "data/DATASET_CARD.md" in names
    for left_out in ("bank_seed.json", "job.json", "plans/", "work/", "journal.jsonl"):
        assert not any(left_out in name for name in names), left_out
    assert summary["files"] == len(names) == 10
    assert (tmp_path / "out.zip.sha256").read_text().startswith(summary["sha256"])


def test_two_packs_of_the_same_data_are_byte_identical(tmp_path):
    data = tmp_path / "data"
    make_data(data)
    first = pack_dataset(data, tmp_path / "a.zip")["sha256"]
    assert pack_dataset(data, tmp_path / "b.zip")["sha256"] == first


def test_a_missing_part_stops_the_pack(tmp_path):
    data = tmp_path / "data"
    make_data(data)
    (data / "runs.jsonl").unlink()
    with pytest.raises(FileNotFoundError):
        pack_dataset(data, tmp_path / "out.zip")


def make_b2(root):
    for name in (
        "b2/raw/S-9.jsonl",
        "b2/labels/S-9.json",
        "b2/runs.jsonl",
        "b2/state/run_world.json",
        "b2/r2_cards.txt",
        "splits_v2/SPLITS.json",
        "splits_v2/manifest.jsonl",
        "runs/B2-lap/runs/R-05001/actor.out",
        "runs/B2-lap/runs/R-05001/bank_seed.json",
    ):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")


def test_v2_holds_all_of_v1_and_batch_b2_and_v1_never_does(tmp_path):
    data = tmp_path / "data"
    make_data(data)
    make_b2(data)
    v1 = set(zipfile.ZipFile(pack_dataset(data, tmp_path / "v1.zip")["out"]).namelist())
    v2 = set(zipfile.ZipFile(pack_dataset(data, tmp_path / "v2.zip", v2=True)["out"]).namelist())
    assert not any(n.startswith(("data/b2/", "data/splits_v2/")) for n in v1)
    assert v1 < v2  # v2's check runs v1's first, so v2 carries every v1 file
    b2 = {
        "data/b2/raw/S-9.jsonl",
        "data/b2/state/run_world.json",
        "data/b2/r2_cards.txt",
        "data/splits_v2/manifest.jsonl",
        "data/runs/B2-lap/runs/R-05001/actor.out",
    }
    assert b2 <= v2
    assert not any("bank_seed.json" in n for n in v2)


def test_v2_without_batch_b2_stops_the_pack(tmp_path):
    data = tmp_path / "data"
    make_data(data)
    with pytest.raises(FileNotFoundError):
        pack_dataset(data, tmp_path / "v2.zip", v2=True)
