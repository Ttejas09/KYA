"""Dataset v2's checks across both batches (simulation/dataset/v2.py), on tiny made-up folders.

Run records here are metadata only (scenario id + session ids), as the real ones are; no card
text, no real data. The full build is exercised by `kya.py dataset build --v2` on the real batch.
"""

from __future__ import annotations

import json
from pathlib import Path

from simulation.dataset.build import sha256
from simulation.dataset.v2 import (
    card_of,
    card_splits,
    check_v2,
    cross_batch_problems,
    unpaired_test_cards,
)


def write_runs(path: Path, runs: list[tuple]) -> None:
    """(scenario id, session ids[, window]) per run; the window defaults to train."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        json.dumps(
            {
                "scenario_id": run[0],
                "window": run[2] if len(run) > 2 else "train",
                "sessions": [{"session_id": s} for s in run[1]],
            }
        )
        for run in runs
    ]
    path.write_text("".join(line + "\n" for line in lines), encoding="utf-8", newline="\n")


def test_card_of_reads_card_and_variant_and_ignores_other_scenarios() -> None:
    assert card_of("card.sup-12.attack") == ("SUP-12", "attack")
    assert card_of("card.doc-25.twin") == ("DOC-25", "twin")
    assert card_of("bot.credential_stuffing") == (None, None)


def test_card_splits_follows_membership_and_skips_unplaced_sessions(tmp_path: Path) -> None:
    runs = tmp_path / "runs.jsonl"
    write_runs(runs, [("card.sup-1.attack", ["S-a"]), ("card.sup-1.twin", ["S-b", "S-c"])])
    assert card_splits(runs, {"S-a": "train", "S-b": "train", "S-c": None}) == {"SUP-1": {"train"}}


def setup_batches(
    tmp_path: Path, v1_runs: list, v1_membership: dict, b2_runs: list
) -> dict[str, object]:
    write_runs(tmp_path / "runs.jsonl", v1_runs)
    write_runs(tmp_path / "b2" / "runs.jsonl", b2_runs)
    return {"membership": v1_membership}


def test_a_card_keeps_its_v1_split_in_b2(tmp_path: Path) -> None:
    v1 = setup_batches(
        tmp_path,
        [("card.sup-1.attack", ["S-1"]), ("card.sup-1.twin", ["S-2"])],
        {"S-1": "test", "S-2": "test"},
        [("card.sup-1.attack", ["S-3"]), ("card.sup-1.twin", ["S-4"])],
    )
    assert cross_batch_problems(tmp_path, v1, {"S-3": "test", "S-4": "test"}) == []
    problems = cross_batch_problems(tmp_path, v1, {"S-3": "train", "S-4": "train"})
    assert problems == ["SUP-1: in more than one split (['test', 'train'])"]


def test_a_round_2_card_never_goes_to_test_but_a_blind_card_new_to_b2_may(tmp_path: Path) -> None:
    v1 = setup_batches(
        tmp_path,
        [],
        {},
        [("card.doc-25.attack", ["S-3"]), ("card.doc-25.twin", ["S-4"]),
         ("card.sup-7.attack", ["S-5"]), ("card.sup-7.twin", ["S-6"])],
    )  # fmt: skip
    test = {"S-3": "test", "S-4": "test", "S-5": "test", "S-6": "test"}
    problems = cross_batch_problems(tmp_path, v1, test, non_blind={"DOC-25"})
    assert problems == ["DOC-25: a round-2 (non-blind) card is in test"]  # SUP-7: blind, fine


def test_b2_needs_as_many_twins_as_attacks_per_card(tmp_path: Path) -> None:
    v1 = setup_batches(
        tmp_path,
        [],
        {},
        [
            ("card.req-16.attack", ["S-3"]),
            ("card.req-16.attack", ["S-5"]),
            ("card.req-16.twin", ["S-4"]),
        ],
    )
    problems = cross_batch_problems(tmp_path, v1, {"S-3": "train", "S-4": "train", "S-5": "train"})
    assert problems == ["REQ-16: 2 attack runs, 1 twins in train"]


def b2_with_v2_summary(tmp_path: Path) -> None:
    """An empty v1 (no sessions), one B2 session, and a v2 summary that matches them."""
    splits = tmp_path / "splits"
    splits.mkdir()
    (splits / "manifest.jsonl").write_text("", encoding="utf-8")
    v1 = {"manifest_sha256": sha256(splits / "manifest.jsonl"), "files": {}}
    (splits / "SPLITS.json").write_text(json.dumps(v1), encoding="utf-8")
    for folder, suffix in (("raw", ".jsonl"), ("labels", ".json")):
        (tmp_path / "b2" / folder).mkdir(parents=True)
        (tmp_path / "b2" / folder / f"S-1{suffix}").write_text("{}", encoding="utf-8")
    v2 = tmp_path / "splits_v2"
    v2.mkdir()
    (v2 / "manifest.jsonl").write_text("", encoding="utf-8")
    summary = {
        "v1_splits_sha256": sha256(splits / "SPLITS.json"),
        "manifest_sha256": sha256(v2 / "manifest.jsonl"),
        "files": {
            "S-1": {
                "log": sha256(tmp_path / "b2" / "raw" / "S-1.jsonl"),
                "label": sha256(tmp_path / "b2" / "labels" / "S-1.json"),
            }
        },
    }
    (v2 / "SPLITS.json").write_text(json.dumps(summary), encoding="utf-8")


def test_check_v2_is_clean_after_a_build(tmp_path: Path) -> None:
    b2_with_v2_summary(tmp_path)
    assert check_v2(tmp_path) == []


def test_check_v2_finds_an_edited_b2_label_an_added_session_and_a_v1_change(
    tmp_path: Path,
) -> None:
    b2_with_v2_summary(tmp_path)
    (tmp_path / "b2" / "labels" / "S-1.json").write_text('{"x": 1}', encoding="utf-8")
    (tmp_path / "b2" / "labels" / "S-2.json").write_text("{}", encoding="utf-8")
    summary = tmp_path / "splits" / "SPLITS.json"
    summary.write_text(summary.read_text(encoding="utf-8") + " ", encoding="utf-8")
    problems = check_v2(tmp_path)
    assert "S-1: its label changed after the build" in problems
    assert "S-2: in data/b2 but not in v2 (added after the build)" in problems
    assert "data/splits/SPLITS.json (v1) changed after v2's build" in problems


def test_check_v2_without_a_build_says_so(tmp_path: Path) -> None:
    assert check_v2(tmp_path)[0].startswith("no data/splits_v2/SPLITS.json")


def test_a_test_card_whose_runs_dont_pair_up_is_dropped_whole(tmp_path: Path) -> None:
    """A run that failed every time leaves its card unpaired in test: the whole card goes."""
    runs = tmp_path / "b2" / "runs.jsonl"
    write_runs(
        runs,
        [("card.cht-9.attack", ["S-1"], "test"), ("card.cht-9.twin", ["S-2"], "test"),
         ("card.cht-9.twin", ["S-3"], "test"), ("card.sup-7.attack", ["S-4"], "test"),
         ("card.sup-7.twin", ["S-5"], "test"), ("card.mer-1.attack", ["S-6"], "train")],
    )  # fmt: skip
    assert unpaired_test_cards(runs) == {"CHT-9"}
    write_runs(tmp_path / "runs.jsonl", [])
    problems = cross_batch_problems(tmp_path, {"membership": {}}, {"S-4": "test", "S-5": "test"})
    assert problems == ["MER-1: 1 attack runs, 0 twins in train"]  # only outside test is fatal
