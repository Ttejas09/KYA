"""The v2 retrain's gate and its reading of the frozen model (training/fusion_v2.py)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from engine.fusion import MODEL_PATH
from training.dataset import integrity_problems_v2, load_dataset
from training.fusion import CODES, KINDS
from training.fusion_v2 import frozen_model, gate


def aucs(v1: float, b2: float, v2: float) -> dict[str, dict]:
    return {
        name: {"before_calibration": {"auc": auc}}
        for name, auc in (("v1 validation", v1), ("B2 validation", b2), ("v2 validation", v2))
    }


def test_the_gate_passes_only_when_every_check_holds() -> None:
    old = aucs(0.96, 0.80, 0.90)
    assert gate(old, aucs(0.955, 0.80, 0.91))["passed"]  # within G1's 0.01, ties pass G2
    assert not gate(old, aucs(0.94, 0.95, 0.95))["passed"]  # worse on v1 by more than 0.01
    assert not gate(old, aucs(0.97, 0.79, 0.95))["passed"]  # worse on unseen B2 validation
    assert not gate(old, aucs(0.97, 0.90, 0.89))["passed"]  # worse on v2 validation


def test_the_frozen_model_is_read_exactly_as_stored() -> None:
    meta = json.loads(MODEL_PATH.read_text(encoding="utf-8"))
    fitted = frozen_model()
    assert list(fitted.baselines) == [meta["baselines"][k] for k in KINDS]
    assert {c: w for c, w in zip(CODES, fitted.weights, strict=True) if w} == {
        c: w for c, w in meta["weights"].items() if w
    }
    assert [fitted.low, fitted.high] == meta["p_bounds"]


def test_v2_is_refused_without_its_build(tmp_path: Path) -> None:
    assert integrity_problems_v2(tmp_path)[0].startswith("no data/splits_v2/SPLITS.json")
    with pytest.raises(ValueError):
        load_dataset(version="3", data_dir=tmp_path)


def test_no_retrain_after_v2s_test_was_read(tmp_path: Path, monkeypatch) -> None:
    from training import fusion_v2

    read = tmp_path / "test.json"
    read.write_text("{}", "utf-8")
    monkeypatch.setattr(fusion_v2, "TEST_READ", read)
    monkeypatch.setattr(fusion_v2, "ROOT", tmp_path)
    with pytest.raises(RuntimeError, match="read already"):
        fusion_v2.train_fusion_v2(tmp_path)
