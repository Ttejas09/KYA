"""The actor lane with model A (design p.12-13, PLAN 2.8): who is driving, and the evidence.

How it works:
1. **Loaded once.** models/actor_a/ (written by `python kya.py train actor-a`) is read when the
   engine is imported, never per request (AGENTS.md invariant 11): the LightGBM trees
   (model.txt), and the classes, feature order and temperature (model.json). The file's SHA-256
   must match model.json, so a half-copied or edited model is refused, not used.
2. **The same features as training.** The decision-point events go through
   engine/actor_features.py, exactly as training/actor_model.py did, so a feature means the same
   thing at both ends. Missing features stay NaN.
3. **Class probabilities** come from the trees, divided by the temperature fitted on validation.
   The most likely class is the session's `agent_class`.
4. **Why, in words.** LightGBM splits each prediction into one contribution per feature (its
   SHAP values). The feature that pushed hardest towards the chosen class is named in the class
   finding: "Behaviour matches an AI agent (typing 31 ms a key)". The class findings are info
   (0 points): being an agent is never a penalty by itself (p.12). The declared automation flag
   and a headless browser are reported as their own info findings.
5. **Fail safe.** No model on disk, a broken file or any error: `actor_estimate` raises, and the
   scorer marks the actor lane degraded (at least a step-up, invariant 4).
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import lightgbm
import numpy as np

from common.reason_codes import format_inr
from engine.actor_features import BASE_FEATURES, base_features, feature_vector
from engine.evidence import item

MODEL_DIR = Path(__file__).resolve().parents[1] / "models" / "actor_a"
CLASS_CODES = {
    "human": "ACTOR_HUMAN",
    "scripted_bot": "ACTOR_SCRIPTED_BOT",
    "llm_agent": "ACTOR_LLM_AGENT",
}
# How each feature reads in a reason, given its value.
SIGNALS = {
    "events": lambda v: f"{v:.0f} events in the visit",
    "duration_s": lambda v: f"a visit of {v:.1f} s",
    "gap_median_ms": lambda v: f"a median of {v:.0f} ms between events",
    "gap_cv": lambda v: f"gaps between events varying {v:.1f}x their mean",
    "gap_entropy_bits": lambda v: f"a rhythm of {v:.1f} bits between events",
    "short_gap_share": lambda v: f"{v:.0%} of gaps under 150 ms",
    "long_pause_share": lambda v: f"{v:.0%} of gaps over 1.5 s",
    "think_before_click_share": lambda v: f"a pause before {v:.0%} of clicks",
    "keystrokes": lambda v: f"{v:.0f} keystrokes",
    "keystrokes_per_field": lambda v: f"{v:.1f} keystrokes a field",
    "ms_per_keystroke": lambda v: f"typing {v:.0f} ms a key",
    "keystroke_gap_cv": lambda v: f"key gaps varying {v:.2f}x their mean",
    "field_fill_ms": lambda v: f"{v / 1000:.1f} s to fill a field",
    "submit_without_typing_share": lambda v: f"{v:.0%} of forms sent without typing",
    "page_views": lambda v: f"{v:.0f} pages viewed",
    "distinct_page_share": lambda v: f"{v:.0%} of pages distinct",
    "direct_jump_share": lambda v: f"{v:.0%} of pages reached without a click",
    "same_page_again_share": lambda v: f"the same page again {v:.0%} of the time",
    "api_calls_per_min": lambda v: f"{v:.0f} requests a minute",
    "api_gap_cv": lambda v: f"request gaps varying {v:.1f}x their mean",
    "resubmit_share": lambda v: f"{v:.0%} of forms sent again",
    "automation_flag": lambda v: "automation flag " + ("on" if v else "off"),
    "headless_user_agent": lambda v: "a headless browser" if v else "a browser with a screen",
    "default_viewport": lambda v: "a default automation window" if v else "a non-default window",
    "viewport_fills_screen": lambda v: "a window the size of the screen" if v else "a window",
    "timezone_not_india": lambda v: "a timezone outside India" if v else "an Indian timezone",
    "language_not_india": lambda v: "a language with no India region" if v else "an Indian locale",
    "touch_input": lambda v: "touch input" if v else "mouse input",
    "pay_page_dwell_ms": lambda v: f"{v / 1000:.1f} s on the payment page",
    "log10_amount": lambda v: f"a payment of about ₹{format_inr(round(10**v - 1))}",  # log10(a+1)
    "pay_dwell_vs_other_pages": lambda v: f"{v:.1f}x the usual time on the payment page",
}


class ActorModelUnavailable(RuntimeError):
    """No usable model A on disk: the actor lane is degraded."""


@dataclass(frozen=True)
class ActorModel:
    booster: lightgbm.Booster
    classes: tuple[str, ...]
    temperature: float
    version: str
    fingerprint: str = ""  # 12 characters of the hash of both files: names this very training


@dataclass(frozen=True)
class ActorEstimate:
    probabilities: dict[str, float]
    agent_class: str
    evidence: list[dict[str, Any]]


def load_actor_model(folder: Path = MODEL_DIR) -> ActorModel:
    meta_path, model_path = folder / "model.json", folder / "model.txt"
    if not meta_path.is_file() or not model_path.is_file():
        raise ActorModelUnavailable("models/actor_a/ is missing: run `kya.py train actor-a`")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    text = model_path.read_text(encoding="utf-8")
    if hashlib.sha256(text.encode("utf-8")).hexdigest() != meta["model_sha256"]:
        raise ActorModelUnavailable("models/actor_a/model.txt doesn't match its model.json")
    if tuple(meta["features"]) != BASE_FEATURES:
        raise ActorModelUnavailable("model A was trained on other features than the engine's")
    return ActorModel(
        booster=lightgbm.Booster(model_str=text),
        classes=tuple(meta["classes"]),
        temperature=float(meta["temperature"]),
        version=meta["model_version"],
        fingerprint=hashlib.sha256(meta_path.read_bytes() + text.encode("utf-8")).hexdigest()[:12],
    )


def _load_once() -> ActorModel | None:
    try:
        return load_actor_model()
    except (ActorModelUnavailable, OSError, ValueError, KeyError):
        return None  # scored as degraded, never as a guess


ACTOR_MODEL = _load_once()


def calibrated(raw: np.ndarray, temperature: float) -> np.ndarray:
    logits = np.log(np.clip(raw, 1e-12, 1.0)) / temperature
    logits -= logits.max()
    out = np.exp(logits)
    return out / out.sum()


def strongest_signal(model: ActorModel, row: np.ndarray, chosen: int, values: dict) -> str:
    """The feature whose value pushed hardest towards the chosen class, in words."""
    width = len(BASE_FEATURES) + 1  # each class's contributions, then its bias
    contributions = model.booster.predict(row, pred_contrib=True)[0]
    mine = contributions[chosen * width : chosen * width + len(BASE_FEATURES)]
    for index in np.argsort(-mine):
        name = BASE_FEATURES[int(index)]
        value = values[name]
        if mine[index] > 0 and value is not None and math.isfinite(value):
            return SIGNALS[name](value)
    return "no single signal stood out"


def actor_estimate(
    events: list[dict[str, Any]], model: ActorModel | None = ACTOR_MODEL
) -> ActorEstimate:
    """The class probabilities and the actor lane's findings for the decision-point events."""
    if model is None:
        raise ActorModelUnavailable("model A is not loaded")
    values = base_features(events)
    row = np.array([feature_vector(values)], dtype=float)
    probs = calibrated(model.booster.predict(row)[0], model.temperature)
    chosen = int(np.argmax(probs))
    agent_class = model.classes[chosen]
    cited = [events[-1]["event_id"]] if events else []
    signal = strongest_signal(model, row, chosen, values)
    evidence = [item(CLASS_CODES[agent_class], cited, signal=signal)]
    if values["automation_flag"] == 1.0:
        flagged = [e["event_id"] for e in events if (e.get("client") or {}).get("automation_flag")]
        evidence.append(item("AUTOMATION_FLAG_PRESENT", flagged[:1]))
    if values["headless_user_agent"] == 1.0:
        evidence.append(item("HEADLESS_BROWSER", cited))
    probabilities = {c: float(p) for c, p in zip(model.classes, probs, strict=True)}
    return ActorEstimate(probabilities, agent_class, evidence)
