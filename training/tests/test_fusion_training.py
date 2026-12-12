"""Fitting fusion (training/fusion.py, PLAN 2.12): the table, the bounded fit, the strength
rule, calibration, and the model file the engine reads.

Made-up decisions and golden logs in a temporary folder, never the real data/.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from engine.fusion import MIN_RULE_WEIGHT, load_fusion_model, model_problems
from training import fusion as tf
from training.dataset import Session
from training.replay import replay

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = ROOT / "contracts" / "golden"
DAY_MS = 86_400_000


def item(code: str, available: bool = True) -> dict:
    return {"code": code, "available": available, "points": 0.0}


def decision(sid: str, codes: list[str], fraud: bool, kind="payment", copy=False, group=None):
    """Just what build_table reads from a replayed decision."""
    session = SimpleNamespace(
        tx={"transaction": {"amount": 1000}} if kind == "payment" else None,
        events=[],
        customer={"balance_inr": 5000},
    )
    lanes = SimpleNamespace(
        kind=kind, ledger=[item(c) for c in codes], signed_requests=False, session=session
    )
    label = {"is_fraud": fraud}
    owner = Session(sid, "train", label, Path("."), group or sid, "P" if copy else None, ())
    return SimpleNamespace(session=owner, lanes=lanes)


def column(table: tf.Table, code: str) -> np.ndarray:
    return table.x[:, tf.CODES.index(code)]


def test_the_table_has_one_row_per_decision_and_a_visit_counts_once():
    table = tf.build_table(
        [
            decision("S-a", ["FIRST_TIME_PAYEE"], True),
            decision("S-a", ["FIRST_TIME_PAYEE", "AMOUNT_UNUSUAL"], True),
            decision("S-b", ["AMOUNT_TYPICAL"], False, kind="other"),
        ]
    )
    assert table.weight.tolist() == [0.5, 0.5, 1.0]
    assert column(table, "AMOUNT_UNUSUAL").tolist() == [0, 1, 0]
    assert table.kind.tolist() == [[1, 0], [1, 0], [0, 1]]
    assert table.y.tolist() == [1, 1, 0]
    assert table.exposure.tolist()[:2] == [1000, 1000]


def test_signups_unavailable_items_info_and_the_class_only_mandate_absent_are_left_out():
    table = tf.build_table(
        [
            decision("S-s", ["FIRST_TIME_PAYEE"], True, kind="signup"),
            decision("S-a", ["MANDATE_ABSENT", "ACTOR_SCRIPTED_BOT", "AGENT_UNSIGNED"], True),
        ]
    )
    assert len(table.y) == 1  # the sign-up is not a fusion decision (PLAN 3.15)
    assert table.x.sum() == 0  # class-only floor, info items: never inputs
    unavailable = decision("S-u", [], False)
    unavailable.lanes.ledger = [item("FIRST_TIME_PAYEE", available=False)]
    assert tf.build_table([unavailable]).x.sum() == 0


def test_mandate_absent_counts_when_a_gateway_check_saw_the_agent():
    d = decision("S-a", ["MANDATE_ABSENT"], True)
    d.lanes.signed_requests = True
    assert column(tf.build_table([d]), "MANDATE_ABSENT").tolist() == [1]


def synthetic(n: int = 400, seed: int = 7) -> tf.Table:
    """Decisions where FIRST_TIME_PAYEE truly adds 2 log-odds and the rest is noise."""
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n):
        first = rng.random() < 0.5
        fraud = rng.random() < 1 / (1 + math.exp(-(-1.0 + 2.0 * first)))
        rows.append(decision(f"S-{i}", ["FIRST_TIME_PAYEE"] if first else [], fraud))
    return tf.build_table(rows)


def test_the_fit_recovers_a_known_effect():
    baselines, weights = tf.fit_weights(synthetic(4000), 1e-5)
    assert baselines[0] == pytest.approx(-1.0, abs=0.15)
    assert weights[tf.CODES.index("FIRST_TIME_PAYEE")] == pytest.approx(2.0, abs=0.2)


def test_weights_never_leave_the_catalogue_bounds():
    """Support that only ever appears on fraud stays at 0, never turns into risk; a block rule
    that only ever appears on legitimate decisions stays at its floor's minimum."""
    rows = [decision(f"S-f{i}", ["AMOUNT_TYPICAL"], True) for i in range(30)]
    rows += [decision(f"S-l{i}", ["MANDATE_AMOUNT_EXCEEDED"], False) for i in range(30)]
    rows += [decision(f"S-x{i}", [], i % 2 == 0) for i in range(30)]
    _, weights = tf.fit_weights(tf.build_table(rows), 1e-4)
    assert weights[tf.CODES.index("AMOUNT_TYPICAL")] == 0.0
    assert weights[tf.CODES.index("MANDATE_AMOUNT_EXCEEDED")] == MIN_RULE_WEIGHT["block"]
    low, high = tf.bounds()
    assert np.all(weights >= low[len(tf.KINDS) :]) and np.all(weights <= high[len(tf.KINDS) :])
    assert weights[tf.CODES.index("LOGIN_FAILURE_BURST")] == 0.0  # never seen: at its bound


def test_the_strength_is_the_strongest_within_one_standard_error_of_the_best():
    table = synthetic()
    table.group = np.array([f"G{i % 10}" for i in range(len(table.y))])
    strength, scores = tf.choose_strength(table)
    best = min(scores.values(), key=lambda s: s["log_loss"])
    assert scores[str(strength)]["log_loss"] <= best["log_loss"] + best["standard_error"]
    stronger = [s for s in tf.STRENGTHS if s > strength]
    assert all(
        scores[str(s)]["log_loss"] > best["log_loss"] + best["standard_error"] for s in stronger
    )


def test_only_real_decisions_are_scored_in_cross_validation():
    """Copies help fit each fold but are never what a fold is judged on."""
    table = synthetic(100)
    table.real[:] = False
    with pytest.raises(ValueError, match="no real decisions"):
        tf.choose_strength(table)


def test_p_bounds_follow_the_rule_of_succession():
    assert tf.p_bounds(58) == (1 / 60, 59 / 60)


def test_the_saved_model_is_one_the_engine_accepts_and_reads_back(tmp_path, monkeypatch):
    train, validation = synthetic(300, seed=1), synthetic(60, seed=2)
    fitted = tf.fit_and_calibrate(train, validation, 1e-3)
    report = {"data_digest": "0" * 64, "validation": {"calibrated": {"decisions": 60}}}
    meta = tf.model_meta(fitted, report)
    assert model_problems(meta) == []
    path = tmp_path / "model.json"
    path.write_text(json.dumps(meta), "utf-8")
    model = load_fusion_model(path)
    assert (model.p_low, model.p_high) == tf.p_bounds(60)
    raw = tf.raw_log_odds(validation, fitted.baselines, fitted.weights)
    engine_p = [
        min(
            max(float(np.interp(r, model.calibration_x, model.calibration_y)), model.p_low),
            model.p_high,
        )
        for r in raw
    ]
    trained_p = tf.calibrated(raw, fitted.cal_x, fitted.cal_y, fitted.low, fitted.high)
    assert np.allclose(engine_p, trained_p)
    assert np.all(np.diff(model.calibration_y) >= 0)


def test_the_calibration_is_fitted_on_validation_only():
    """Swapping the training table changes the weights; swapping validation changes only the
    calibration map, which is read from validation alone."""
    train, validation = synthetic(300, seed=1), synthetic(60, seed=2)
    a = tf.fit_and_calibrate(train, validation, 1e-3)
    b = tf.fit_and_calibrate(train, synthetic(60, seed=3), 1e-3)
    assert np.array_equal(a.weights, b.weights) and np.array_equal(a.baselines, b.baselines)
    assert (a.cal_x, a.cal_y) != (b.cal_x, b.cal_y)


def golden_session(tmp: Path, name: str, sid: str, shift_ms: int) -> Session:
    log = json.loads((next(GOLDEN.glob(f"{name}*")) / "log.json").read_text("utf-8"))
    log = [dict(e, session_id=sid, timestamp_ms=e["timestamp_ms"] + shift_ms) for e in log]
    path = tmp / f"{sid}.jsonl"
    path.write_text("".join(json.dumps(e) + "\n" for e in log), "utf-8")
    label = {"is_fraud": True, "split": "train"}
    return Session(sid, "train", label, path, f"group-{sid}", None, ())


def test_replayed_goldens_make_the_rows_fusion_expects(tmp_path):
    """G04 (a payment), G08 (credential stuffing, no payment) and G10 (a sign-up farm): the
    sign-up is left out, the burst is an input, and G06's class-only MANDATE_ABSENT is not."""
    sessions = [
        golden_session(tmp_path, name, f"S-{name}", i * DAY_MS)
        for i, name in enumerate(("G04", "G08", "G10", "G06"))
    ]
    result = replay(sessions, seed=[])
    table = tf.build_table(result.decisions)
    kinds = [d.lanes.kind for d in result.decisions]
    assert sorted(kinds) == ["other", "payment", "payment", "signup"]
    assert len(table.y) == 3
    g06 = next(d for d in result.decisions if d.session.session_id == "S-G06")
    assert "MANDATE_ABSENT" in {i["code"] for i in g06.lanes.ledger}
    assert column(table, "MANDATE_ABSENT").sum() == 0
    assert column(table, "LOGIN_FAILURE_BURST").sum() == 1
