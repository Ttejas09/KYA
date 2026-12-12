"""The actor lane with model A (PLAN 2.8): loaded once, refused if edited, info only, fail safe."""

from __future__ import annotations

import copy
import importlib
import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from engine.actor_features import ALL_FEATURES
from engine.actor_model import (
    ACTOR_MODEL,
    MODEL_DIR,
    SIGNALS,
    ActorModelUnavailable,
    actor_estimate,
    calibrated,
    load_actor_model,
)
from engine.score import score
from engine.tests.golden_store import golden_view

ROOT = Path(__file__).resolve().parents[2]
# engine/__init__.py exports the function `score`, which hides the module of the same name.
score_module = importlib.import_module("engine.score")
G02 = ROOT / "contracts" / "golden" / "G02_legit_agent_in_mandate"


def golden(folder: Path) -> tuple[list[dict], dict]:
    log = json.loads((folder / "log.json").read_text("utf-8"))
    expected = json.loads((folder / "expected.json").read_text("utf-8"))
    return log, expected


def test_the_model_is_loaded_once_at_import():
    assert ACTOR_MODEL is not None
    assert ACTOR_MODEL.classes == ("human", "scripted_bot", "llm_agent")
    assert ACTOR_MODEL.temperature >= 1.0  # calibration may soften, never sharpen


def test_an_edited_model_file_is_refused(tmp_path):
    shutil.copytree(MODEL_DIR, tmp_path / "actor_a")
    model = tmp_path / "actor_a" / "model.txt"
    model.write_text(model.read_text("utf-8") + "\n", "utf-8")
    with pytest.raises(ActorModelUnavailable, match="doesn't match"):
        load_actor_model(tmp_path / "actor_a")


def test_a_model_trained_on_other_features_is_refused(tmp_path):
    shutil.copytree(MODEL_DIR, tmp_path / "actor_a")
    meta_path = tmp_path / "actor_a" / "model.json"
    meta = json.loads(meta_path.read_text("utf-8"))
    meta["features"] = meta["features"][::-1]
    meta_path.write_text(json.dumps(meta), "utf-8")
    with pytest.raises(ActorModelUnavailable, match="other features"):
        load_actor_model(tmp_path / "actor_a")


def test_no_model_on_disk_is_unavailable(tmp_path):
    with pytest.raises(ActorModelUnavailable, match="missing"):
        load_actor_model(tmp_path)
    with pytest.raises(ActorModelUnavailable):
        actor_estimate([], model=None)


def test_temperature_never_changes_the_most_likely_class():
    raw = np.array([0.2, 0.7, 0.1])
    for t in (1.0, 2.0, 8.0):
        out = calibrated(raw, t)
        assert out.argmax() == 1 and abs(out.sum() - 1) < 1e-9
    assert calibrated(raw, 4.0).max() < raw.max()


def test_every_feature_can_be_put_in_words():
    assert set(SIGNALS) == set(ALL_FEATURES)  # model B reads base + extended
    for name, words in SIGNALS.items():
        assert isinstance(words(1.0), str) and isinstance(words(0.0), str), name


def test_the_class_finding_is_info_and_names_a_signal():
    log, _ = golden(G02)
    estimate = actor_estimate(score_module.decision_point(log))
    finding = estimate.evidence[0]
    assert finding["code"] == "ACTOR_LLM_AGENT" and finding["points"] == 0
    assert "(" in finding["text"] and finding["params"]["signal"]
    assert abs(sum(estimate.probabilities.values()) - 1) < 1e-9


def test_identity_fields_never_change_the_estimate():
    """Invariant 7: who an actor claims to be is the authenticity lane's, never the actor's."""
    log, _ = golden(G02)
    events = score_module.decision_point(log)
    renamed = copy.deepcopy(events)
    for event in renamed:
        for key in ("agent_id", "principal_id", "session_id"):
            if key in event:
                event[key] = "X-RENAMED"
        if isinstance(event.get("device"), dict) and "device_hash" in event["device"]:
            event["device"]["device_hash"] = "dh_renamed"
        if isinstance(event.get("client"), dict) and "network_hash" in event["client"]:
            event["client"]["network_hash"] = "nh_renamed"
        event.pop("agent_mandate", None)
    assert actor_estimate(events).probabilities == actor_estimate(renamed).probabilities


def test_a_broken_actor_lane_degrades_to_a_step_up(monkeypatch):
    def broken(_events):
        raise RuntimeError("model file unreadable")

    monkeypatch.setattr(score_module, "actor_estimate", broken)
    log, expected = golden(G02)
    decision = score(log, golden_view(expected.get("store_facts", {}), log))
    assert "actor" in decision["details"]["degraded"]
    assert decision["agent_class"] == "human"  # equal odds: the class is not used
    assert decision["action"] != "allow"
