"""The actor lane after PLAN 3.2-3.4: model B, the conformal novelty score, mixed sessions, and
the extended telemetry's info findings."""

from __future__ import annotations

import copy
import importlib
import json
import shutil
from pathlib import Path

import numpy as np
import pytest
from mapie.classification import SplitConformalClassifier
from sklearn.base import BaseEstimator, ClassifierMixin

from common.contracts import decision_problems, to_base
from engine import actor_model, novelty
from engine.actor_features import ALL_FEATURES
from engine.actor_model import ACTOR_MODEL, ACTOR_MODEL_B, actor_estimate
from engine.segments import Segment, change_points, segments_of, session_class
from engine.tests.golden_store import golden_view

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = ROOT / "contracts" / "golden"
score_module = importlib.import_module("engine.score")


def golden(name: str) -> tuple[list[dict], dict]:
    folder = next(GOLDEN.glob(f"{name}*"))
    log = json.loads((folder / "log.json").read_text("utf-8"))
    return log, json.loads((folder / "expected.json").read_text("utf-8"))


def scored(name: str) -> dict:
    log, expected = golden(name)
    return score_module.score(log, golden_view(expected.get("store_facts", {}), log))


# --- model B ----------------------------------------------------------------------------------


def test_model_b_is_loaded_once_on_base_plus_extended_features():
    assert ACTOR_MODEL_B is not None and ACTOR_MODEL_B.features == ALL_FEATURES
    assert ACTOR_MODEL_B.temperature >= 1.0


def test_the_log_picks_the_model_b_with_telemetry_a_without():
    log, _ = golden("G02")
    events = score_module.decision_point(log)
    assert actor_estimate(events).model.startswith(ACTOR_MODEL_B.version)
    base = to_base(events)
    assert actor_estimate(base).model.startswith(ACTOR_MODEL.version)


def test_identity_fields_never_change_model_b():
    log, _ = golden("G02")
    events = score_module.decision_point(log)
    renamed = copy.deepcopy(events)
    for event in renamed:
        for key in ("agent_id", "principal_id", "session_id"):
            if key in event:
                event[key] = "X-RENAMED"
        event.pop("agent_mandate", None)
    assert actor_estimate(events).probabilities == actor_estimate(renamed).probabilities


# --- novelty ----------------------------------------------------------------------------------


def test_the_p_value_counts_calibration_scores_at_least_as_bad():
    cal = np.array([0.0, 0.1, 0.2, 0.3])
    assert novelty.p_value(cal, 0.0) == 1.0  # as typical as the most typical: 5/5
    assert novelty.p_value(cal, 0.25) == 2 / 5  # 0.3 and itself
    assert novelty.p_value(cal, 0.9) == 1 / 5  # worse than all of them


class Fixed(BaseEstimator, ClassifierMixin):
    def __init__(self, probs=None):
        self.probs = probs
        self.classes_ = np.arange(3)

    def fit(self, x, y=None):
        return self

    def predict_proba(self, x):
        return self.probs[np.asarray(x, dtype=int).ravel()]


def test_novel_is_exactly_mapies_empty_prediction_set():
    rng = np.random.default_rng(7)
    cal = rng.dirichlet([8, 1, 1], 60)
    y = cal.argmax(axis=1)  # a model that is right on its calibration data
    new = np.vstack([rng.dirichlet([8, 1, 1], 40), rng.dirichlet([1, 1, 1], 40)])
    scores = np.sort(1 - cal[np.arange(60), y])
    model = novelty.NoveltyModel("t", 0.1, {"fp": scores})
    ours = [novelty.is_novel(model, novelty.novelty(model, "fp", p)) for p in new]
    conformal = SplitConformalClassifier(Fixed(np.vstack([cal, new])), confidence_level=0.9)
    conformal.conformalize(np.arange(60).reshape(-1, 1), y)
    _, sets = conformal.predict_set(np.arange(60, 140).reshape(-1, 1))
    assert ours == list(~sets[:, :, 0].any(axis=1))
    assert any(ours) and not all(ours)


def test_the_trained_calibration_belongs_to_the_loaded_actor_models():
    assert novelty.NOVELTY_MODEL is not None
    assert set(novelty.NOVELTY_MODEL.scores) == {ACTOR_MODEL.fingerprint, ACTOR_MODEL_B.fingerprint}


def test_an_edited_novelty_file_is_refused(tmp_path):
    shutil.copy(novelty.MODEL_PATH, tmp_path / "model.json")
    meta = json.loads((tmp_path / "model.json").read_text("utf-8"))
    meta["alpha"] = 0.5
    (tmp_path / "model.json").write_text(json.dumps(meta), "utf-8")
    with pytest.raises(novelty.NoveltyUnavailable, match="content hash"):
        novelty.load_novelty_model(tmp_path / "model.json")


def test_without_novelty_the_decision_lists_it_degraded_and_steps_up(monkeypatch):
    original = actor_estimate

    def no_novelty(events):
        return original(events, novelty_model=None)

    monkeypatch.setattr(score_module, "actor_estimate", no_novelty)
    decision = scored("G01")
    details = decision["details"]
    assert decision_problems(decision) == []
    assert "novelty" in details["degraded"] and details["novelty"] == 1.0
    assert details["action_candidates"]["novelty_floor"] == "step_up"


def test_a_familiar_session_has_no_novelty_floor_and_a_novel_one_does():
    familiar = scored("G01")["details"]  # a person paying a bill, like the recordings
    assert familiar["degraded"] == [] and familiar["action_candidates"]["novelty_floor"] is None
    assert "NOVEL_SESSION" not in {i["code"] for i in familiar["evidence"]}
    novel = scored("G11")["details"]  # a hand-written scraper, unlike any recording
    assert novel["action_candidates"]["novelty_floor"] == "step_up"
    found = next(i for i in novel["evidence"] if i["code"] == "NOVEL_SESSION")
    assert found["points"] == 0 and float(found["params"]["novelty"]) == pytest.approx(
        novel["novelty"], abs=0.01
    )


# --- mixed sessions ---------------------------------------------------------------------------


def timed(gaps: list[float], kind: str = "click") -> list[dict]:
    t, out = 1_800_000_000_000, []
    for n, gap in enumerate(gaps):
        t += gap
        out.append({"event_id": f"e{n}", "event_type": kind, "timestamp_ms": int(t)})
    return out


def test_a_shift_in_rhythm_is_found_near_where_it_happened():
    rng = np.random.default_rng(3)
    person = list(rng.lognormal(np.log(900), 0.8, 60))  # slow, uneven
    script = list(rng.lognormal(np.log(25), 0.2, 60))  # fast, even
    cuts = change_points(timed(person + script))
    assert cuts and abs(cuts[0] - 60) <= 3
    assert change_points(timed([700.0, 1100.0] * 60)) == []  # one steady rhythm: one driver


def test_segments_merge_unsure_and_same_class_neighbours(monkeypatch):
    events = timed([1000.0] * 90)
    monkeypatch.setattr("engine.segments.change_points", lambda _: [30, 60])
    answers = iter([("human", 0.99), ("llm_agent", 0.6), ("human", 0.99)])
    assert segments_of(events, lambda _: next(answers)) is None  # unsure middle: one driver
    answers = iter([("human", 0.99), ("llm_agent", 0.99), ("llm_agent", 0.99)])
    found = segments_of(events, lambda _: next(answers))
    assert [s.actor_class for s in found] == ["human", "llm_agent"]
    assert found[1].from_ms == events[30]["timestamp_ms"]


def test_the_labelling_rule_picks_the_session_class():
    seg = Segment
    assert session_class([seg(0, "human", 1), seg(1, "llm_agent", 1)]) == "llm_agent"
    assert session_class([seg(0, "llm_agent", 1), seg(1, "human", 1)]) == "llm_agent"
    both = [seg(0, "scripted_bot", 1), seg(1, "llm_agent", 1)]
    assert session_class(both) == "llm_agent"  # the payment's driver wins (p.6)
    assert session_class([seg(0, "human", 1), seg(1, "human", 1)]) == "human"


def test_a_mixed_session_reaches_the_decision(monkeypatch):
    log, expected = golden("G01")
    start = score_module.decision_point(log)[0]["timestamp_ms"]
    later = score_module.decision_point(log)[10]["timestamp_ms"]
    found = [Segment(start, "human", 0.99), Segment(later, "llm_agent", 0.99)]
    monkeypatch.setattr(actor_model, "segments_of", lambda events, classify: found)
    decision = score_module.score(log, golden_view(expected.get("store_facts", {}), log))
    details = decision["details"]
    assert decision_problems(decision) == []
    assert decision["agent_class"] == "llm_agent"
    assert details["segments"] == [
        {"from_ms": start, "actor_class": "human"},
        {"from_ms": later, "actor_class": "llm_agent"},
    ]
    mixed = next(i for i in details["evidence"] if i["code"] == "MIXED_SESSION")
    assert mixed["points"] == 0 and "person to a language-model agent" in mixed["text"]


# --- the extended telemetry's info findings ---------------------------------------------------


def test_extended_findings_appear_on_an_agent_and_not_on_a_person():
    agent = {i["code"] for i in scored("G02")["details"]["evidence"]}
    assert {"TELEPORT_CLICKS", "VALUES_WITHOUT_TYPING"} <= agent
    person = {i["code"] for i in scored("G01")["details"]["evidence"]}
    assert not person & {"TELEPORT_CLICKS", "VALUES_WITHOUT_TYPING", "ACTED_ON_UNSEEN_ELEMENT"}


def test_active_probe_responses_surface_honeypot_and_stale_selector_findings():
    from engine.actor_features import probe_features

    log, expected = golden("G02")
    dp = score_module.decision_point(log)
    tx_idx = max(i for i, e in enumerate(log) if e["event_type"] == "transaction")
    at_ms = log[tx_idx - 1]["timestamp_ms"] + 1
    probed = [
        *log[:tx_idx],
        {
            "session_id": log[0]["session_id"],
            "event_id": "e991",
            "timestamp_ms": at_ms,
            "event_type": "probe_issued",
            "page": "/transfer",
            "probe_issued": {"probe_id": "pr-hp-1", "probe": "honeypot_field"},
        },
        {
            "session_id": log[0]["session_id"],
            "event_id": "e992",
            "timestamp_ms": at_ms + 1,
            "event_type": "probe_response",
            "page": "/transfer",
            "probe_response": {
                "probe_id": "pr-hp-1",
                "probe": "honeypot_field",
                "outcome": "filled",
            },
        },
        {
            "session_id": log[0]["session_id"],
            "event_id": "e993",
            "timestamp_ms": at_ms + 2,
            "event_type": "probe_response",
            "page": "/transfer",
            "probe_response": {
                "probe_id": "pr-sh-1",
                "probe": "shifting_page_code",
                "outcome": "stale_selector",
            },
        },
        *log[tx_idx:],
    ]
    decision = score_module.score(probed, golden_view(expected.get("store_facts", {}), probed))
    assert decision_problems(decision) == []
    codes = {i["code"] for i in decision["details"]["evidence"]}
    assert {"HONEYPOT_FILLED", "STALE_SELECTOR_USED"} <= codes

    # Unprobed session returns None rather than 0 for unissued probes.
    assert probe_features(dp)["honeypot_filled"] is None
    pf = probe_features(probed)
    assert pf["honeypot_filled"] == 1.0
    assert pf["stale_selector_used"] == 1.0
    assert pf["hidden_instruction_followed"] is None


def test_stake_blind_timing_needs_a_large_payment_and_no_extra_dwell():
    from engine.actor_model import stake_blind_timing

    def visit(amount, pay_dwell_ms):
        views = [
            {"event_id": f"e{i}", "event_type": "page_view", "timestamp_ms": 1000 * i}
            for i in (0, 4, 8)
        ]  # ordinary pages: 4 s each; the payment page opens at 8 s
        tx = {
            "event_id": "e9",
            "event_type": "transaction",
            "timestamp_ms": 8000 + pay_dwell_ms,
            "transaction": {"amount": amount},
        }
        return [*views, tx]

    assert stake_blind_timing(visit(50_000, 3000)) == ["e8", "e9"]  # no slower than elsewhere
    assert stake_blind_timing(visit(50_000, 30_000)) == []  # a person stopping to check
    assert stake_blind_timing(visit(500, 3000)) == []  # small stakes say nothing
    assert stake_blind_timing(visit(50_000, 3000)[1:]) == []  # too few pages to compare
