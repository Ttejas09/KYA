"""Training helpers (PLAN 2.8, 3.20): the split as training reads it, decisions, calibration.

Runs on a made-up split in a temporary folder built from golden logs, never on the real data/.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from training.actor_model import (
    CLASSES,
    TEMPERATURE_RANGE,
    build_samples,
    calibration_error,
    fit_temperature,
    with_temperature,
)
from training.dataset import DatasetChanged, decision_inputs, integrity_problems, load_dataset

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = ROOT / "contracts" / "golden"


def golden(name: str) -> tuple[list[dict], dict]:
    folder = next(GOLDEN.glob(f"{name}*"))
    log = json.loads((folder / "log.json").read_text("utf-8"))
    label = json.loads((folder / "label.json").read_text("utf-8"))
    return log, label


def fake_split(root: Path, rows: list[tuple[str, str, str, str | None]]) -> Path:
    """Write logs, labels, manifest and SPLITS.json: (session id, golden, split, parent)."""
    data = root / "data"
    files, manifest = {}, []
    for session_id, name, split, parent in rows:
        log, label = golden(name)
        log = [dict(e, session_id=session_id) for e in log]
        label = dict(label, session_id=session_id, split=split)
        home = data / "generated" if parent else data
        if parent:
            label["origin"] = "fitted_generator"
        (home / "raw").mkdir(parents=True, exist_ok=True)
        (home / "labels").mkdir(parents=True, exist_ok=True)
        log_path, label_path = (
            home / "raw" / f"{session_id}.jsonl",
            home / "labels" / f"{session_id}.json",
        )
        log_path.write_text("".join(json.dumps(e) + "\n" for e in log), "utf-8")
        label_path.write_text(json.dumps(label), "utf-8")
        files[session_id] = {
            "log": hashlib.sha256(log_path.read_bytes()).hexdigest(),
            "label": hashlib.sha256(label_path.read_bytes()).hexdigest(),
        } | ({"generated": True} if parent else {})
        manifest.append(
            {
                "session_id": session_id,
                "split": split,
                "flags": [],
                "run_id": f"R-{session_id}",
                "volunteer_group": None,
                "parent_session_id": parent,
            }
        )
    (data / "splits").mkdir(parents=True, exist_ok=True)
    lines = "".join(json.dumps(m) + "\n" for m in manifest)
    (data / "splits" / "manifest.jsonl").write_bytes(lines.encode("utf-8"))
    summary = {
        "files": files,
        "membership": {m["session_id"]: m["split"] for m in manifest},
        "manifest_sha256": hashlib.sha256(lines.encode("utf-8")).hexdigest(),
    }
    (data / "splits" / "SPLITS.json").write_text(json.dumps(summary), "utf-8")
    return data


def test_test_sessions_are_never_returned_unless_asked_for(tmp_path):
    data = fake_split(
        tmp_path,
        [
            ("S-a", "G01", "train", None),
            ("S-b", "G02", "validation", None),
            ("S-c", "G05", "test", None),
        ],
    )
    assert [s.session_id for s in load_dataset(data_dir=data)] == ["S-a", "S-b"]
    assert [s.session_id for s in load_dataset(("test",), data)] == ["S-c"]


def test_a_copy_carries_its_parents_group(tmp_path):
    data = fake_split(tmp_path, [("S-a", "G02", "train", None), ("S-a2", "G02", "train", "S-a")])
    sessions = {s.session_id: s for s in load_dataset(data_dir=data)}
    assert sessions["S-a2"].generated and not sessions["S-a"].generated


def test_a_file_changed_after_the_build_stops_training(tmp_path):
    data = fake_split(tmp_path, [("S-a", "G01", "train", None)])
    assert integrity_problems(data) == []
    log = data / "raw" / "S-a.jsonl"
    log.write_text(log.read_text("utf-8") + "\n", "utf-8")
    assert integrity_problems(data) == ["S-a: its log changed after the build"]
    with pytest.raises(DatasetChanged):
        load_dataset(data_dir=data)


def test_one_decision_per_payment_and_none_after_it():
    log, _ = golden("G02")
    decisions = decision_inputs(log)
    payments = [e for e in log if e["event_type"] == "transaction"]
    assert len(decisions) == len(payments)
    assert decisions[-1][-1]["event_type"] == "transaction"
    assert all(e["event_type"] != "payment_outcome" for d in decisions for e in d)
    bot_log, _ = golden("G11")  # no payment: decided at its last event
    assert len(decision_inputs(bot_log)) == 1


def test_each_session_weighs_the_same_whatever_its_payments(tmp_path):
    data = fake_split(tmp_path, [("S-a", "G01", "train", None), ("S-b", "G09", "train", None)])
    samples = build_samples(load_dataset(data_dir=data))
    # A session's decisions add up to its class's weight: 2 sessions / (3 classes x 1 session).
    for owner in set(samples.session.tolist()):
        assert samples.weight[samples.session == owner].sum() == pytest.approx(2 / 3)
    assert set(samples.y.tolist()) == {CLASSES.index("human"), CLASSES.index("scripted_bot")}


def test_calibration_may_soften_never_sharpen():
    probs = np.array([[0.9, 0.05, 0.05], [0.1, 0.8, 0.1], [0.1, 0.1, 0.8]])
    y, w = np.array([0, 1, 2]), np.ones(3)
    t = fit_temperature(probs, y, w)  # all right: sharpening would help, and is not allowed
    assert TEMPERATURE_RANGE[0] <= t <= TEMPERATURE_RANGE[1]
    assert t == pytest.approx(1.0, abs=0.05)
    out = with_temperature(probs, 3.0)
    assert (out.argmax(axis=1) == probs.argmax(axis=1)).all()


def test_calibration_error_is_zero_when_confidence_matches_accuracy():
    probs = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
    assert calibration_error(probs, np.array([0, 1]), np.ones(2)) == 0.0
    assert calibration_error(probs, np.array([1, 0]), np.ones(2)) == 1.0


def test_an_edited_manifest_stops_training(tmp_path):
    data = fake_split(tmp_path, [("S-a", "G02", "train", None), ("S-a2", "G02", "train", "S-a")])
    manifest = data / "splits" / "manifest.jsonl"
    manifest.write_bytes(manifest.read_bytes().replace(b"R-S-a2", b"R-elsewhere"))
    assert integrity_problems(data) == ["data/splits/manifest.jsonl changed after the build"]
    with pytest.raises(DatasetChanged):
        load_dataset(data_dir=data)


def test_model_b_reads_only_decisions_with_extended_telemetry(tmp_path):
    """G08 is a plain-HTTP bot: no pointer, scroll or field telemetry, so the engine gives it to
    model A and model B never trains on it (PLAN 3.2)."""
    from engine.actor_features import ALL_FEATURES
    from training.actor_b import SPEC_B

    data = fake_split(tmp_path, [("S-a", "G02", "train", None), ("S-b", "G08", "train", None)])
    sessions = load_dataset(data_dir=data)
    a, b = build_samples(sessions), build_samples(sessions, SPEC_B)
    assert set(a.session.tolist()) == {0, 1} and set(b.session.tolist()) == {0}
    assert b.x.shape[1] == len(ALL_FEATURES)


def test_novelty_training_reads_train_and_validation_only(tmp_path, monkeypatch):
    """The novelty trainer loads train + validation only (invariant 6)."""
    import training.novelty as novelty_training

    asked = []
    monkeypatch.setattr(
        novelty_training, "load_dataset", lambda splits, data_dir: asked.append(splits) or []
    )
    with pytest.raises(Exception):  # noqa: B017 - stops once nothing is loaded
        novelty_training.train_novelty(tmp_path)
    assert asked == [("train", "validation")]
