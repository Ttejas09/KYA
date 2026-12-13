"""Fusion in the engine (design p.19-20, PLAN 2.12), with a small hand-made model.

A model is written by hand so every rule can be tested whatever was trained: the bounds a model
must obey to be loaded, what counts as an input, calibration and its limits, the points. On the
11 goldens, with the hand-made model and with the trained one (models/fusion/, `kya.py train
fusion`), the actor class never moves p_fraud (p.12, p.14) and every decision keeps the
contract. Fitting itself is tested in training/tests/test_fusion_training.py.
"""

from __future__ import annotations

import importlib
import json
import math
from pathlib import Path

import numpy as np
import pytest

from common.contracts import decision_problems
from common.decision_math import cost_optimal_action
from common.reason_codes import placeholders
from engine import fusion
from engine.actor_model import CLASS_CODES, ActorEstimate
from engine.evidence import CATALOGUE, item
from engine.fusion import (
    MIN_RULE_WEIGHT,
    POINTS_PER_NAT,
    FusionUnavailable,
    content_hash,
    counts_in_fusion,
    decision_kind,
    fuse,
    load_fusion_model,
    model_problems,
    weight_bounds,
    weighted_codes,
)
from engine.tests.golden_store import golden_view

# engine/__init__.py exports the function score(), which hides the module of the same name.
engine_score = importlib.import_module("engine.score")

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = sorted((ROOT / "contracts" / "golden").glob("G*"))
CLASSES = ("human", "scripted_bot", "llm_agent")


def finding(code: str, ids: tuple[str, ...] = ("e",)) -> dict:
    """An evidence item with every placeholder of its sentence filled with a stand-in."""
    words = {name: "1" for name in placeholders(CATALOGUE["codes"][code]["template"])}
    return item(code, list(ids), **words)


def hand_weight(entry: dict) -> float:
    """A risk adds 0.7 log-odds, a support takes 0.7 away, a rule finding weighs its minimum."""
    low, high = weight_bounds(entry)
    if entry["direction"] == "learned":
        return 0.2
    if entry["direction"] == "support":
        return -0.7
    return max(low, 0.7)


def hand_meta() -> dict:
    x = np.linspace(-10, 10, 41)
    meta = {
        "model_version": "fusion-test",
        "baselines": {"payment": -1.0, "other": -2.0},
        "weights": {code: hand_weight(e) for code, e in weighted_codes().items()},
        "calibration": {"x": x.tolist(), "y": (1 / (1 + np.exp(-x))).tolist()},
        "p_bounds": [0.0125, 0.9875],
        "validation_decisions": 78,  # 1/80 = 0.0125 (D4)
    }
    meta["content_sha256"] = content_hash(meta)
    return meta


def rehash(meta: dict) -> dict:
    meta["content_sha256"] = content_hash(meta)
    return meta


@pytest.fixture
def model(tmp_path):
    path = tmp_path / "model.json"
    path.write_text(json.dumps(hand_meta()), encoding="utf-8")
    return load_fusion_model(path)


# --- what a model must obey to be loaded ----------------------------------------------------


def test_a_hand_made_model_within_every_bound_loads(model):
    assert model_problems(hand_meta()) == []
    assert model.weights["MANDATE_AMOUNT_EXCEEDED"] == pytest.approx(MIN_RULE_WEIGHT["block"])


def test_a_rule_finding_weighs_at_least_its_floors_old_points():
    """Invariant 2: the model can make a rule weigh more, never less."""
    assert MIN_RULE_WEIGHT["block"] * POINTS_PER_NAT == pytest.approx(30)
    assert MIN_RULE_WEIGHT["hold"] * POINTS_PER_NAT == pytest.approx(20)
    assert MIN_RULE_WEIGHT["step_up"] * POINTS_PER_NAT == pytest.approx(12)
    meta = hand_meta()
    meta["weights"]["MANDATE_PERIOD_LIMIT_EXCEEDED"] = MIN_RULE_WEIGHT["hold"] - 0.01
    assert any("MANDATE_PERIOD_LIMIT_EXCEEDED" in p for p in model_problems(rehash(meta)))


@pytest.mark.parametrize(
    ("code", "weight"),
    [
        ("FIRST_TIME_PAYEE", -0.1),  # a risk that would make a payment look safer
        ("PAYEE_SAVED_BENEFICIARY", 0.1),  # a support that would make it look riskier
        ("AMOUNT_UNUSUAL", math.inf),
        ("AMOUNT_TYPICAL", float("nan")),
    ],
)
def test_a_weight_against_its_codes_direction_is_refused(code, weight):
    meta = hand_meta()
    meta["weights"][code] = weight
    assert any(code in p for p in model_problems(rehash(meta)))


def test_every_weighed_code_needs_a_weight_and_info_codes_have_none():
    meta = hand_meta()
    del meta["weights"]["NAME_CLOSE_MATCH"]
    meta["weights"]["ACTOR_SCRIPTED_BOT"] = 0.5  # info: the class is never a fusion input
    problems = model_problems(rehash(meta))
    assert any("NAME_CLOSE_MATCH" in p and "ACTOR_SCRIPTED_BOT" in p for p in problems)
    assert all(CATALOGUE["codes"][c]["direction"] != "info" for c in weighted_codes())


def test_an_edited_model_file_is_refused(tmp_path):
    meta = hand_meta()
    meta["weights"]["FIRST_TIME_PAYEE"] = 5.0  # edited by hand, hash not updated
    path = tmp_path / "model.json"
    path.write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(FusionUnavailable, match="content_sha256"):
        load_fusion_model(path)
    with pytest.raises(FusionUnavailable, match="missing"):
        load_fusion_model(tmp_path / "absent.json")


@pytest.mark.parametrize(
    "calibration",
    [
        {"x": [0.0, 0.0, 1.0], "y": [0.1, 0.2, 0.3]},  # x not strictly increasing
        {"x": [0.0, 1.0], "y": [0.5, 0.4]},  # y decreasing
        {"x": [0.0, 1.0], "y": [0.5, 1.2]},  # not a probability
        {"x": [0.0], "y": [0.5]},
        {"x": [0.0, float("nan"), 1.0], "y": [0.1, 0.2, 0.3]},  # NaN fails every comparison
        {"x": [0.0, 1.0], "y": [0.1, float("nan")]},
    ],
)
def test_a_broken_calibration_is_refused(calibration):
    meta = hand_meta()
    meta["calibration"] = calibration
    assert any("calibration" in p for p in model_problems(rehash(meta)))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("p_bounds", [1e-12, 1 - 1e-12]),  # claims more certainty than 78 decisions support
        ("validation_decisions", 0),
        ("validation_decisions", 78.0),
        ("baselines", {"payment": float("nan"), "other": -2.0}),
        ("baselines", {"payment": True, "other": -2.0}),
    ],
)
def test_bounds_and_baselines_must_be_finite_and_d4s(field, value):
    meta = hand_meta()
    meta[field] = value
    assert model_problems(rehash(meta))


def test_each_trained_model_is_named_by_its_own_fingerprint(model, monkeypatch):
    """Invariant 9: two trainings with one version number never look alike in the audit."""
    meta = hand_meta()
    assert model.fingerprint == meta["content_sha256"][:12]
    monkeypatch.setattr(engine_score, "FUSION_MODEL", model)
    assert f"f:{model.fingerprint[:8]}" in engine_score.models_version()


# --- inputs, calibration, points ------------------------------------------------------------


def test_the_class_alone_adds_nothing_while_a_signed_requests_missing_mandate_does(model):
    """MANDATE_ABSENT set by the class alone (no gateway check) is policy, not score (p.12)."""
    absent = item("MANDATE_ABSENT", ["e1"])
    assert not counts_in_fusion(absent, signed_requests=False)
    assert counts_in_fusion(absent, signed_requests=True)
    neutral = fuse(model, "payment", [], signed_requests=False)
    class_only = fuse(model, "payment", [absent, item("ACTOR_SCRIPTED_BOT", [], signal="x")], False)
    assert class_only.p_fraud == neutral.p_fraud and class_only.points == {}
    signed = fuse(model, "payment", [absent], signed_requests=True)
    assert signed.p_fraud > neutral.p_fraud


def test_unavailable_and_info_items_are_not_inputs(model):
    missing = {**item("FIRST_TIME_PAYEE", ["e1"]), "available": False, "points": 0}
    info = item("NAME_LOOKUP_UNAVAILABLE", ["e2"])
    assert fuse(model, "payment", [missing, info], False).points == {}


def test_points_are_the_weight_on_the_trust_score_scale(model):
    fused = fuse(model, "payment", [item("FIRST_TIME_PAYEE", ["e1"])], False)
    assert fused.points == {"FIRST_TIME_PAYEE": round(-0.7 * POINTS_PER_NAT, 2)}
    assert fused.baseline_points == round(1.0 * POINTS_PER_NAT, 2)
    assert fused.raw_log_odds == pytest.approx(-1.0 + 0.7)
    assert fused.p_fraud == pytest.approx(1 / (1 + math.exp(0.3)), abs=1e-3)


def test_calibration_never_says_certainly_safe_or_certainly_fraud(model):
    """D4: with n validation decisions, p stays within [1/(n+2), (n+1)/(n+2)]."""
    supports = [finding(c) for c in ("PAYEE_SAVED_BENEFICIARY", "AMOUNT_TYPICAL", "KNOWN_DEVICE")]
    safe = fuse(model, "other", supports * 1, False)
    assert safe.p_fraud >= model.p_low
    huge = [finding(c) for c in ("MANDATE_AMOUNT_EXCEEDED", "MANDATE_PAYEE_NOT_ALLOWED")]
    assert fuse(model, "payment", huge, False).p_fraud <= model.p_high
    assert fusion.calibrated(model, -1e9) == model.p_low
    assert fusion.calibrated(model, 1e9) == model.p_high


def flat_model(tmp_path):
    """A calibration flat at 0 below raw -2, as isotonic maps are: strong support sinks there."""
    meta = hand_meta()
    meta["calibration"] = {"x": [-10.0, -2.0, 0.0, 10.0], "y": [0.0, 0.0, 0.5, 1.0]}
    path = tmp_path / "flat.json"
    path.write_text(json.dumps(rehash(meta)), encoding="utf-8")
    return load_fusion_model(path)


def test_a_rule_still_counts_after_a_flat_calibration(tmp_path):
    """D2 and p.12: a block rule adds at least its 30 points (4.159 log-odds) to what the rest of
    the evidence gives, even where the calibration no longer moves."""
    model = flat_model(tmp_path)
    support = [finding(c) for c in ("PAYEE_SAVED_BENEFICIARY", "AMOUNT_TYPICAL", "KNOWN_DEVICE")]
    rest = fuse(model, "payment", support, False).p_fraud
    assert rest == model.p_low  # deep in the flat stretch
    breach = fuse(model, "payment", [*support, finding("MANDATE_AMOUNT_EXCEEDED")], False)
    odds = lambda p: p / (1 - p)  # noqa: E731
    assert odds(breach.p_fraud) >= odds(rest) * math.exp(MIN_RULE_WEIGHT["block"]) * (1 - 1e-9)
    # The class-only MANDATE_ABSENT is no rule input: it lifts nothing.
    assert fuse(model, "payment", [*support, item("MANDATE_ABSENT", ["e"])], False).p_fraud == rest


def test_a_code_counts_once_however_many_items_carry_it(model):
    """Training's rows are 0/1 per code, so the engine adds each code's weight once too."""
    once = fuse(model, "payment", [finding("FIRST_TIME_PAYEE")], False)
    twice = fuse(
        model, "payment", [finding("FIRST_TIME_PAYEE"), finding("FIRST_TIME_PAYEE")], False
    )
    assert once.p_fraud == twice.p_fraud


def test_a_kind_of_decision_with_no_baseline_is_degraded(model):
    """Sign-ups wait for cross-session memory (PLAN 3.15): their only evidence is the class."""
    with pytest.raises(FusionUnavailable, match="signup"):
        fuse(model, "signup", [], False)
    with pytest.raises(FusionUnavailable):
        fuse(None, "payment", [], False)


def test_decision_kind():
    assert decision_kind({"event_id": "t"}, []) == "payment"
    assert decision_kind(None, [{"page": "/signup"}]) == "signup"
    assert decision_kind(None, [{"page": "/"}]) == "other"


# --- the goldens through the scorer, with the hand-made model --------------------------------


def golden(folder: Path):
    expected = json.loads((folder / "expected.json").read_text("utf-8"))
    log = json.loads((folder / "log.json").read_text("utf-8"))
    return expected, log


def score_golden(folder: Path):
    expected, log = golden(folder)
    return engine_score.score(log, golden_view(expected.get("store_facts", {}), log))


TRAINED = fusion.FUSION_MODEL  # read once at import, as the service does


def test_a_trained_model_file_on_disk_is_one_the_engine_loads():
    """A model file the engine refused would leave fusion degraded without anyone noticing."""
    if fusion.MODEL_PATH.exists():
        assert TRAINED is not None
        assert model_problems(json.loads(fusion.MODEL_PATH.read_text("utf-8"))) == []


@pytest.fixture(params=["hand-made", "trained"])
def with_model(request, model, monkeypatch):
    chosen = model if request.param == "hand-made" else TRAINED
    if chosen is None:
        pytest.skip("no trained model in models/fusion/ yet")
    monkeypatch.setattr(engine_score, "FUSION_MODEL", chosen)
    return chosen


@pytest.mark.parametrize("folder", GOLDEN, ids=lambda f: f.name[:3])
def test_every_golden_keeps_the_contract_with_fusion(with_model, folder):
    decision = score_golden(folder)
    assert decision_problems(decision) == []
    details = decision["details"]
    kind = "signup" if details["exposure_basis"] == "signup_default" else "fused"
    assert ("fusion" in details["degraded"]) == (kind == "signup")
    assert "novelty" not in details["degraded"]  # built (PLAN 3.3) and measured on every golden
    for entry in details["evidence"]:
        if CATALOGUE["codes"][entry["code"]]["direction"] == "info":
            assert entry["points"] == 0, entry["code"]


@pytest.mark.parametrize("folder", GOLDEN, ids=lambda f: f.name[:3])
def test_the_actor_class_never_moves_p_fraud(with_model, monkeypatch, folder):
    """p.14: the actor class alone can never trigger a block. Each golden is scored three times,
    the actor lane answering each class in turn, everything else as logged: p_fraud and the
    cheapest action never change, and the class adds at most a step-up floor."""
    answers = []
    for actor_class in CLASSES:

        def estimate(events, actor_class=actor_class):
            cited = [events[-1]["event_id"]]
            probabilities = {c: (0.98 if c == actor_class else 0.01) for c in CLASSES}
            finding = item(CLASS_CODES[actor_class], cited, signal="a test")
            return ActorEstimate(probabilities, actor_class, [finding])

        monkeypatch.setattr(engine_score, "actor_estimate", estimate)
        decision = score_golden(folder)
        assert decision_problems(decision) == []
        answers.append(decision)
    details = [d["details"] for d in answers]
    assert len({d["p_fraud"] for d in details}) == 1
    assert len({d["action_candidates"]["cost_optimal"] for d in details}) == 1
    p, exposure = details[0]["p_fraud"], details[0]["exposure_inr"]
    basis = details[0]["exposure_basis"]  # a sign-up's stops at hold (contract 1.18.0)
    assert details[0]["action_candidates"]["cost_optimal"] == cost_optimal_action(
        p, exposure, basis
    )
    human_floor = details[0]["action_candidates"]["rule_floor"]
    for d in details[1:]:  # software drivers: the floor rises to a step-up at most
        floor = d["action_candidates"]["rule_floor"]
        assert floor == human_floor or (human_floor is None and floor == "step_up")


def test_a_rule_floors_reason_is_shown_even_when_smaller_reasons_crowd_it_out():
    ledger = [{**finding(c), "points": -9.0} for c in (
        "FIRST_TIME_PAYEE", "AMOUNT_UNUSUAL", "UNUSUAL_HOUR", "NEW_AGENT_FOR_CUSTOMER", "AGENT_NEW",
        "PAYEE_NEW_ACCOUNT")]  # fmt: skip
    ledger.append({**item("MANDATE_ABSENT", ["e"]), "points": 0})
    shown = engine_score.shown_reasons(ledger, "step_up", "step_up")
    assert len(shown) == 5 and shown[-1]["code"] == "MANDATE_ABSENT"
    assert engine_score.shown_reasons(ledger, "hold", "step_up") == ledger[:5]


@pytest.mark.parametrize("trouble", ["late", "broken"])
@pytest.mark.parametrize("lane", ["context", "allegiance", "authority", "authenticity"])
def test_a_lane_that_was_not_fully_looked_at_never_lowers_p_fraud(
    with_model, monkeypatch, lane, trouble
):
    """Invariants 3 and 4: G03 (the hijack showpiece) with one lane late or broken. Its risk
    findings are missing, so fusion alone would find the payment safer; p stays at 0.5 or above."""
    folder = next(f for f in GOLDEN if f.name.startswith("G03"))
    expected, log = golden(folder)
    view = golden_view(expected.get("store_facts", {}), log)
    if trouble == "late":
        lanes = engine_score.ledger_of(log, view, replay_overruns=[lane])
    else:

        def broken(s, view):
            raise RuntimeError("a test")

        monkeypatch.setitem(engine_score.LANES, lane, broken)
        lanes = engine_score.ledger_of(log, view, replay_overruns=[])
    decision = engine_score.decide(lanes, log)
    assert decision_problems(decision) == []
    assert lane in lanes.incomplete and lane in decision["details"]["degraded"]
    assert decision["details"]["p_fraud"] >= 0.5


def test_a_late_actor_model_alone_leaves_p_fraud_to_the_evidence(with_model):
    """Model A's findings are info (0 points): it running late loses no weighed evidence, so p
    is fusion's. The bot signals breaking would (they are weighed)."""
    folder = next(f for f in GOLDEN if f.name.startswith("G01"))
    expected, log = golden(folder)
    lanes = engine_score.ledger_of(
        log, golden_view(expected.get("store_facts", {}), log), replay_overruns=["actor"]
    )
    assert "actor" in lanes.degraded and lanes.incomplete == []


def test_an_allow_never_shows_a_risk_even_one_weighed_at_zero():
    ledger = [
        {**finding("PAYEE_SAVED_BENEFICIARY"), "points": 18.6},
        {**finding("FIRST_TIME_PAYEE"), "points": -0.0},
        {**finding("PAYEE_FROM_FLAGGED_CONTENT"), "points": 0.0},
        {**item("AGENT_UNSIGNED", ["e"]), "points": 0.0},
    ]
    shown = [i["code"] for i in engine_score.shown_reasons(ledger, "allow", None)]
    assert shown == ["PAYEE_SAVED_BENEFICIARY", "AGENT_UNSIGNED"]


def test_without_a_model_fusion_is_degraded_as_before(monkeypatch):
    monkeypatch.setattr(engine_score, "FUSION_MODEL", None)
    decision = score_golden(next(f for f in GOLDEN if f.name.startswith("G04")))
    assert decision_problems(decision) == []
    assert decision["details"]["p_fraud"] == 0.5
    assert decision["details"]["degraded"] == ["fusion"]


def test_decide_can_be_given_another_fusion_model_without_changing_the_live_one(model):
    """Evaluation compares two fusion models (evaluation/v2_test.py); the default stays live."""
    expected, log = golden(GOLDEN[0])
    lanes = engine_score.ledger_of(log, golden_view(expected.get("store_facts", {}), log), [])
    fused = fusion.fuse(model, lanes.kind, list(lanes.ledger), lanes.signed_requests).p_fraud
    other = engine_score.decide(lanes, log, fusion_model=model)["details"]["p_fraud"]
    assert other == (max(fused, 0.5) if lanes.incomplete else fused)
    assert (
        engine_score.decide(lanes, log)["details"]["versions"]
        != engine_score.decide(lanes, log, fusion_model=model)["details"]["versions"]
        or TRAINED is None
    )
