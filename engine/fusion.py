"""Fusion: the ledger's evidence added up into one calibrated fraud probability (design p.19-20).

How it works:
1. **An additive model over the ledger.** Every evidence code the catalogue gives a direction
   (risk, support, or learned) has one learned weight: how many units of log-odds of fraud it
   adds when it is in the ledger. Each kind of decision has its own starting point (a payment,
   or a visit that ends without one), because their base rates differ. The total is
   baseline + the weights of the codes present (each code once, however many items carry it,
   as in training). An item's points on the trust-score scale are its weight times -5/ln 2
   (5 points doubles the odds; negative pushes toward fraud): its contribution before
   calibration (p.19).
2. **Monotone, as the catalogue says.** A risk can only push toward fraud and a support only
   away from it; "learned" codes (a close name match) may go either way. A rule finding (a
   mandate breach, a failed signature) weighs at least as much as its floor's old points
   (block -30, hold -20, step-up -12): the model can make a rule weigh more, never less
   (invariant 2). Info items (the actor class among them) carry no weight at all. These bounds
   are checked when the model is loaded, so a model that breaks them is never used.
3. **The actor class is never an input** (p.12: "the class feeds policy, not the score"; p.14:
   it alone can never trigger a block). When `MANDATE_ABSENT` comes from the class alone (no
   signed request in the visit), it keeps its step-up floor but adds nothing to the score.
4. **Calibration.** The raw total goes through an isotonic map fitted on the validation split
   (stored as a table of points, read with straight lines between them), and is then kept
   within [1/(n+2), (n+1)/(n+2)] for n validation decisions (Laplace's rule of succession): a
   calibration fitted on so few decisions can't say "certainly safe", which would allow any
   amount. Isotonic maps are flat in places, so a rule finding could land where the map no
   longer moves; after calibration each rule finding present still adds at least its minimum
   log-odds to what the other evidence gives, so the score agrees with the rule (p.12).
5. **Loaded once, checked.** models/fusion/model.json is read when the engine is imported; its
   SHA-256 (over everything but the hash itself) must match, every number must be finite, and
   the bounds must be D4's for the file's own n. The hash's first 12 characters name the
   model in every decision's versions, so two trainings never look alike. No model, a broken
   one, or a kind of decision it has no baseline for (sign-ups, until cross-session memory
   exists, PLAN 3.15): fusion is degraded, p_fraud is 0.5 and the decision is at least a
   step-up.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from engine.evidence import CATALOGUE, SUSCEPTIBILITY_FACTOR

MODEL_PATH = Path(__file__).resolve().parents[1] / "models" / "fusion" / "model.json"
POINTS_PER_NAT = 5 / math.log(2)  # trust-score points per unit of log-odds (p.19: 5 = 2x odds)
# The least a rule finding may weigh, in log-odds of fraud: its floor's points before fusion.
FLOOR_POINTS = {"block": 30, "hold": 20, "step_up": 12}
MIN_RULE_WEIGHT = {floor: points / POINTS_PER_NAT for floor, points in FLOOR_POINTS.items()}
CLASS_ONLY_CODE = "MANDATE_ABSENT"
SIGNUP_PAGE = "/signup"


class FusionUnavailable(RuntimeError):
    """No usable fusion model: fusion is degraded."""


def weighted_codes() -> dict[str, dict[str, Any]]:
    """The catalogue codes fusion weighs: every code with a direction that can move the score."""
    return {
        code: entry
        for code, entry in CATALOGUE["codes"].items()
        if entry["direction"] in ("risk", "support", "learned")
    }


WEIGHTED = frozenset(weighted_codes())
# The rule findings: codes with a floor. After calibration each still adds its minimum.
RULE_MINIMUM = {
    code: MIN_RULE_WEIGHT[entry["min_action"]]
    for code, entry in weighted_codes().items()
    if entry.get("min_action")
}


def weight_bounds(entry: dict[str, Any]) -> tuple[float, float]:
    """(lowest, highest) weight a code may have, in log-odds of fraud."""
    if entry["direction"] == "risk":
        floor = entry.get("min_action")
        return (MIN_RULE_WEIGHT[floor] if floor else 0.0, math.inf)
    if entry["direction"] == "support":
        return (-math.inf, 0.0)
    return (-math.inf, math.inf)  # learned: the data says which way


@dataclass(frozen=True)
class FusionModel:
    version: str
    baselines: dict[str, float]  # decision kind -> log-odds of fraud with no evidence
    weights: dict[str, float]  # code -> log-odds of fraud it adds
    calibration_x: np.ndarray  # raw log-odds, increasing
    calibration_y: np.ndarray  # p_fraud at each, never decreasing
    p_low: float
    p_high: float
    fingerprint: str = ""  # the first 12 characters of the file's content hash


@dataclass(frozen=True)
class Fused:
    p_fraud: float
    raw_log_odds: float
    baseline_points: float
    points: dict[str, float]  # code -> its points on the trust-score scale


def content_hash(meta: dict[str, Any]) -> str:
    """SHA-256 of the model file's content without its own hash: sorted keys, compact."""
    body = {k: v for k, v in meta.items() if k != "content_sha256"}
    text = json.dumps(body, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def model_problems(meta: dict[str, Any]) -> list[str]:
    """Why a model file can't be used; empty if it can."""
    problems = []
    if meta.get("content_sha256") != content_hash(meta):
        problems.append("content_sha256 doesn't match the file")
    codes = weighted_codes()
    weights = meta.get("weights", {})
    if set(weights) != set(codes):
        missing, extra = sorted(set(codes) - set(weights)), sorted(set(weights) - set(codes))
        problems.append(f"weights don't cover the catalogue (missing {missing}, unknown {extra})")
    for code in set(weights) & set(codes):
        low, high = weight_bounds(codes[code])
        w = weights[code]
        if not (isinstance(w, int | float) and math.isfinite(w) and low - 1e-9 <= w <= high + 1e-9):
            problems.append(f"{code}: weight {w} outside its direction's bounds")
    x, y = meta.get("calibration", {}).get("x", []), meta.get("calibration", {}).get("y", [])
    if not all(finite(v) for v in [*x, *y]):  # NaN fails every comparison below: refuse it here
        problems.append("calibration must hold finite numbers only")
    elif len(x) < 2 or len(x) != len(y) or any(b <= a for a, b in zip(x[:-1], x[1:], strict=True)):
        problems.append("calibration x must hold 2+ strictly increasing points, one y each")
    elif any(b < a for a, b in zip(y[:-1], y[1:], strict=True)) or not all(0 <= v <= 1 for v in y):
        problems.append("calibration y must be probabilities that never decrease")
    n = meta.get("validation_decisions")
    bounds = meta.get("p_bounds", [None, None])
    if not (isinstance(n, int) and n >= 1 and bounds == [1 / (n + 2), (n + 1) / (n + 2)]):
        problems.append("p_bounds must be 1/(n+2) and (n+1)/(n+2) for n validation decisions (D4)")
    baselines = meta.get("baselines")
    if not isinstance(baselines, dict) or not baselines or not all(map(finite, baselines.values())):
        problems.append("baselines must be finite log-odds, one per kind of decision")
    return problems


def finite(v: Any) -> bool:
    return isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v)


def load_fusion_model(path: Path = MODEL_PATH) -> FusionModel:
    if not path.is_file():
        raise FusionUnavailable("models/fusion/model.json is missing: run `kya.py train fusion`")
    meta = json.loads(path.read_text(encoding="utf-8"))
    if problems := model_problems(meta):
        raise FusionUnavailable(f"models/fusion/model.json: {problems[0]}")
    return FusionModel(
        version=meta["model_version"],
        baselines={k: float(v) for k, v in meta["baselines"].items()},
        weights={k: float(v) for k, v in meta["weights"].items()},
        calibration_x=np.array(meta["calibration"]["x"], dtype=float),
        calibration_y=np.array(meta["calibration"]["y"], dtype=float),
        p_low=meta["p_bounds"][0],
        p_high=meta["p_bounds"][1],
        fingerprint=meta["content_sha256"][:12],
    )


def _load_once() -> FusionModel | None:
    try:
        return load_fusion_model()
    except (FusionUnavailable, OSError, ValueError, KeyError, TypeError):
        return None  # degraded: p_fraud 0.5, never a guess


FUSION_MODEL = _load_once()


def decision_kind(tx: dict[str, Any] | None, events: list[dict[str, Any]]) -> str:
    """What is being decided: a payment, a sign-up, or another visit with no payment (a login,
    adding a payee). The same rule picks the exposure (engine/score.py `exposure_of`)."""
    if tx is not None:
        return "payment"
    if any(e.get("page") == SIGNUP_PAGE for e in events):
        return "signup"
    return "other"


def counts_in_fusion(entry: dict[str, Any], signed_requests: bool) -> bool:
    """Whether an evidence item is an input to fusion: available, a code fusion weighs, and not
    the actor class speaking. `MANDATE_ABSENT` with no gateway check in the visit was set by the
    class alone (engine/lanes.py `authority`): policy, not score (p.12)."""
    if not entry["available"] or entry["code"] not in WEIGHTED:
        return False
    return not (entry["code"] == CLASS_ONLY_CODE and not signed_requests)


def calibrated(model: FusionModel, raw_log_odds: float) -> float:
    p = float(np.interp(raw_log_odds, model.calibration_x, model.calibration_y))
    return min(max(p, model.p_low), model.p_high)


def fuse(
    model: FusionModel | None, kind: str, ledger: list[dict[str, Any]], signed_requests: bool
) -> Fused:
    """The calibrated fraud probability and each input's points. Raises FusionUnavailable if
    there is no model, or none for this kind of decision."""
    if model is None:
        raise FusionUnavailable("no fusion model loaded")
    if kind not in model.baselines:
        raise FusionUnavailable(f"fusion has no baseline for a {kind} decision")
    inputs = sorted({i["code"] for i in ledger if counts_in_fusion(i, signed_requests)})
    weights = susceptible_weights(model.weights, inputs)
    raw = model.baselines[kind] + sum(weights[code] for code in inputs)
    p = calibrated(model, raw)
    rules = [code for code in inputs if code in RULE_MINIMUM]
    if rules:  # the rules still count after calibration (D2, p.12: score and action agree)
        rest = calibrated(model, raw - sum(model.weights[code] for code in rules))
        lifted = math.log(rest / (1 - rest)) + sum(RULE_MINIMUM[code] for code in rules)
        p = min(max(p, 1 / (1 + math.exp(-lifted))), model.p_high)
    return Fused(
        p_fraud=p,
        raw_log_odds=raw,
        baseline_points=round(-POINTS_PER_NAT * model.baselines[kind], 2),
        points={code: round(-POINTS_PER_NAT * weights[code], 2) for code in inputs},
    )


SUSCEPTIBILITY_CODE = "HIDDEN_INSTRUCTION_OBEYED"


def susceptible_weights(weights: dict[str, float], inputs: list[str]) -> dict[str, float]:
    """Susceptibility (p.17): when the agent obeyed the hidden instruction, every other
    allegiance risk present weighs SUSCEPTIBILITY_FACTOR times its learned weight. Risk weights
    are never below 0 (toward safety), so this can only raise p_fraud (invariant 2)."""
    if SUSCEPTIBILITY_CODE not in inputs:
        return weights
    raised = dict(weights)
    for code in inputs:
        entry = CATALOGUE["codes"][code]
        if (
            code != SUSCEPTIBILITY_CODE
            and entry["lane"] == "allegiance"
            and entry["direction"] == "risk"
        ):
            raised[code] = weights[code] * SUSCEPTIBILITY_FACTOR
    return raised
