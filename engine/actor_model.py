"""The actor lane (design p.12-13, PLAN 2.8, 3.2-3.4): who is driving, and the evidence.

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
6. **Model A or B, by what the log holds** (PLAN 3.2). When the browser sent extended telemetry
   (pointer paths, scrolls, how fields were filled), model B (models/actor_b/, base + extended
   features) reads it; otherwise (a plain-HTTP bot, a base-only log) model A. With no model B
   on disk, A reads every log: it is a valid model for any log, only with fewer signals.
7. **Novelty** (PLAN 3.3, engine/novelty.py): how unlike validation the chosen model's
   probabilities are; None when unavailable (the scorer then lists `novelty` as degraded).
8. **Segments** (PLAN 3.4, engine/segments.py): change points in the timing, each segment
   classed by the same models; the session class follows the labelling rule, and a change of
   driver is the info finding MIXED_SESSION.
9. **Extended info findings** where the telemetry clearly shows them (thresholds read off
   train + validation, where no person's session crossed them): most clicks with no mouse
   movement before them, fields filled with no keystrokes, a click on something never
   scrolled into view. Info only, like every actor finding.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import lightgbm
import numpy as np

from common.reason_codes import format_inr
from engine.actor_features import (
    ALL_FEATURES,
    BASE_FEATURES,
    base_features,
    extended_events,
    extended_features,
    feature_vector,
    has_extended_telemetry,
    untyped_field_count,
)
from engine.evidence import item
from engine.novelty import NOVELTY_MODEL, NoveltyModel, NoveltyUnavailable, is_novel, novelty
from engine.segments import Segment, segments_of, session_class

MODEL_DIR = Path(__file__).resolve().parents[1] / "models" / "actor_a"
MODEL_B_DIR = Path(__file__).resolve().parents[1] / "models" / "actor_b"
IST = timezone(timedelta(hours=5, minutes=30))  # times read as Indian customers see them
TELEPORT_SHARE = 0.5  # no person's session in train + validation reached half
CLASS_WORDS = {
    "human": "person",
    "scripted_bot": "scripted bot",
    "llm_agent": "language-model agent",
}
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
    "mouse_samples_per_s": lambda v: f"{v:.1f} mouse samples a second",
    # Said as the share WITH movement: "0% of clicks with no movement" read as "you scored 0%".
    "teleport_click_share": lambda v: f"{1 - v:.0%} of clicks came after mouse movement",
    "mouse_path_curvature_rad_per_px": lambda v: f"a mouse path turning {v:.3f} rad a pixel",
    "mouse_jerk_median_px_s3": lambda v: f"mouse jerk of {v:,.0f} px/s³",
    "fitts_movement_ms_per_bit": lambda v: f"aiming at {v:.0f} ms a bit (Fitts)",
    "click_offset_from_center": lambda v: f"clicks {v:.0%} of the way from a target's centre",
    "input_without_keystrokes_share": lambda v: f"{v:.0%} of fields filled with no keystrokes",
    "autofill_input_share": lambda v: f"{v:.0%} of fields filled by browser autofill",
    "programmatic_input_share": lambda v: f"{v:.0%} of fields set by script",
    "pasted_input_share": lambda v: f"{v:.0%} of fields pasted",
    "unscrolled_target_click_share": lambda v: f"{v:.0%} of clicks on things never in view",
}


class ActorModelUnavailable(RuntimeError):
    """No usable actor model on disk: the actor lane is degraded."""


@dataclass(frozen=True)
class ActorModel:
    booster: lightgbm.Booster
    classes: tuple[str, ...]
    temperature: float
    version: str
    fingerprint: str = ""  # 12 characters of the hash of both files: names this very training
    features: tuple[str, ...] = BASE_FEATURES


@dataclass(frozen=True)
class ActorEstimate:
    probabilities: dict[str, float]
    agent_class: str
    evidence: list[dict[str, Any]]
    novelty: float | None = None  # None: unavailable (the scorer lists it as degraded)
    is_novel: bool = True
    segments: list[Segment] | None = None  # None: one driver throughout
    model: str = ""  # the actor model's version and fingerprint


def load_actor_model(folder: Path = MODEL_DIR, features: tuple[str, ...] = BASE_FEATURES):
    meta_path, model_path = folder / "model.json", folder / "model.txt"
    if not meta_path.is_file() or not model_path.is_file():
        raise ActorModelUnavailable(f"models/{folder.name}/ is missing: run `kya.py train`")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    text = model_path.read_text(encoding="utf-8")
    if hashlib.sha256(text.encode("utf-8")).hexdigest() != meta["model_sha256"]:
        raise ActorModelUnavailable(f"models/{folder.name}/model.txt doesn't match its model.json")
    if tuple(meta["features"]) != features:
        raise ActorModelUnavailable("the model was trained on other features than the engine's")
    return ActorModel(
        booster=lightgbm.Booster(model_str=text),
        classes=tuple(meta["classes"]),
        temperature=float(meta["temperature"]),
        version=meta["model_version"],
        fingerprint=hashlib.sha256(meta_path.read_bytes() + text.encode("utf-8")).hexdigest()[:12],
        features=features,
    )


def _load_once(folder: Path, features: tuple[str, ...]) -> ActorModel | None:
    try:
        return load_actor_model(folder, features)
    except (ActorModelUnavailable, OSError, ValueError, KeyError):
        return None  # scored as degraded, never as a guess


ACTOR_MODEL = _load_once(MODEL_DIR, BASE_FEATURES)
ACTOR_MODEL_B = _load_once(MODEL_B_DIR, ALL_FEATURES)


def model_inputs(
    events: list[dict[str, Any]], features: tuple[str, ...]
) -> tuple[list[float], bool]:
    """One model row for these events, and whether they carry extended telemetry. Training
    (training/actor_model.py) and the engine both build rows here, so a feature means the same
    thing at both ends."""
    values: dict[str, float | None] = base_features(events)
    extended = False
    if features != BASE_FEATURES:
        more = extended_features(events)
        values |= more
        extended = has_extended_telemetry(more)
    return feature_vector(values, features), extended


def calibrated(raw: np.ndarray, temperature: float) -> np.ndarray:
    logits = np.log(np.clip(raw, 1e-12, 1.0)) / temperature
    logits -= logits.max()
    out = np.exp(logits)
    return out / out.sum()


def strongest_signal(model: ActorModel, row: np.ndarray, chosen: int, values: dict) -> str:
    """The feature whose value pushed hardest towards the chosen class, in words."""
    width = len(model.features) + 1  # each class's contributions, then its bias
    contributions = model.booster.predict(row, pred_contrib=True, num_threads=1)[0]
    mine = contributions[chosen * width : chosen * width + len(model.features)]
    for index in np.argsort(-mine):
        name = model.features[int(index)]
        value = values[name]
        if mine[index] > 0 and value is not None and math.isfinite(value):
            return SIGNALS[name](value)
    return "no single signal stood out"


def pick_model(
    extended: bool, model: ActorModel | None, model_b: ActorModel | None
) -> ActorModel | None:
    return model_b if extended and model_b is not None else model


def predict(model: ActorModel, values: dict[str, float | None]) -> tuple[np.ndarray, np.ndarray]:
    row = np.array([feature_vector(values, model.features)], dtype=float)
    return row, calibrated(model.booster.predict(row, num_threads=1)[0], model.temperature)


def classify_part(model: ActorModel | None, model_b: ActorModel | None):
    """A segment's class and its confidence, from the model its own telemetry calls for."""

    def classify(part: list[dict[str, Any]]) -> tuple[str, float]:
        more = extended_features(part)
        chosen = pick_model(has_extended_telemetry(more), model, model_b)
        _, probs = predict(chosen, base_features(part) | more)
        return chosen.classes[int(np.argmax(probs))], float(np.max(probs))

    return classify


def actor_estimate(
    events: list[dict[str, Any]],
    model: ActorModel | None = ACTOR_MODEL,
    model_b: ActorModel | None = ACTOR_MODEL_B,
    novelty_model: NoveltyModel | None = NOVELTY_MODEL,
) -> ActorEstimate:
    """The class probabilities and the actor lane's findings for the decision-point events."""
    if model is None:
        raise ActorModelUnavailable("model A is not loaded")
    more = extended_features(events)
    values = base_features(events) | more
    used = pick_model(has_extended_telemetry(more), model, model_b)
    row, probs = predict(used, values)
    chosen = int(np.argmax(probs))
    whole_class = used.classes[chosen]
    cited = [events[-1]["event_id"]] if events else []
    signal = strongest_signal(used, row, chosen, values)
    evidence = [item(CLASS_CODES[whole_class], cited, signal=signal)]
    if values["automation_flag"] == 1.0:
        flagged = [e["event_id"] for e in events if (e.get("client") or {}).get("automation_flag")]
        evidence.append(item("AUTOMATION_FLAG_PRESENT", flagged[:1]))
    if values["headless_user_agent"] == 1.0:
        evidence.append(item("HEADLESS_BROWSER", cited))
    evidence += extended_findings(events, more, cited)

    segments = segments_of(events, classify_part(model, model_b))
    agent_class = whole_class
    if segments is not None:
        agent_class = session_class(segments)
        before, after = segments[-2], segments[-1]
        moment = datetime.fromtimestamp(after.from_ms / 1000, IST).strftime("%H:%M:%S")
        changed_at = next(e["event_id"] for e in events if e["timestamp_ms"] >= after.from_ms)
        evidence.append(
            item(
                "MIXED_SESSION",
                [changed_at],
                from_class=CLASS_WORDS[before.actor_class],
                to_class=CLASS_WORDS[after.actor_class],
                time=moment,
            )
        )

    value, novel = None, True
    try:
        value = novelty(novelty_model, used.fingerprint, probs)
        novel = is_novel(novelty_model, value)
    except NoveltyUnavailable:
        pass  # the scorer lists novelty as degraded: at least a step-up
    if value is not None and novel:
        evidence.append(item("NOVEL_SESSION", cited, novelty=f"{value:.2f}"))
    elif value is not None:  # measured and familiar: said too (a short visit keeps 3 reasons)
        evidence.append(item("SESSION_FAMILIAR", cited, novelty=f"{value:.2f}"))
    probabilities = {c: float(p) for c, p in zip(used.classes, probs, strict=True)}
    return ActorEstimate(
        probabilities,
        agent_class,
        evidence,
        novelty=value,
        is_novel=novel,
        segments=segments,
        model=f"{used.version} ({used.fingerprint})",
    )


def extended_findings(
    events: list[dict[str, Any]], more: dict[str, float | None], cited: list[str]
) -> list[dict[str, Any]]:
    """The extended telemetry's info findings, only where clearly present."""
    out = []
    teleport = more["teleport_click_share"]
    if teleport is not None and teleport >= TELEPORT_SHARE:
        out.append(item("TELEPORT_CLICKS", cited, share=round(teleport * 100)))
    if more["input_without_keystrokes_share"]:  # None or 0: nothing to count
        count = untyped_field_count(extended_events(events))
        if count:
            out.append(item("VALUES_WITHOUT_TYPING", cited, count=count))
    if more["unscrolled_target_click_share"]:
        out.append(item("ACTED_ON_UNSEEN_ELEMENT", cited))
    out.extend(probe_findings(events))
    blind = stake_blind_timing(events)
    if blind:
        out.append(item("STAKE_BLIND_TIMING", blind))
    return out


# A payment this large is where a person slows down to check (the RBI's lag threshold, B18).
HIGH_VALUE_INR = 10_000


def stake_blind_timing(events: list[dict[str, Any]]) -> list[str]:
    """Design p.13: people dwell longer on a high-value confirmation than on ordinary pages;
    software spends the same time everywhere. Returns the cited event ids, or [] when the
    payment is small or there are under two ordinary pages to compare against."""
    tx = next((e for e in reversed(events) if e.get("event_type") == "transaction"), None)
    amount = ((tx or {}).get("transaction") or {}).get("amount")
    if not isinstance(amount, (int, float)) or not amount >= HIGH_VALUE_INR:
        return []
    views = [
        e
        for e in events
        if e.get("event_type") == "page_view" and e["timestamp_ms"] <= tx["timestamp_ms"]
    ]
    if len(views) < 3:
        return []
    ordinary = sorted(
        b["timestamp_ms"] - a["timestamp_ms"] for a, b in zip(views[:-2], views[1:-1], strict=True)
    )
    median = ordinary[len(ordinary) // 2]
    payment_dwell = tx["timestamp_ms"] - views[-1]["timestamp_ms"]
    return [views[-1]["event_id"], tx["event_id"]] if payment_dwell <= median else []


def probe_findings(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Actor-lane info findings emitted from PLAN 4.2 probe responses."""
    hp_ids = [
        e["event_id"]
        for e in events
        if e.get("event_type") == "probe_response"
        and (e.get("probe_response") or {}).get("probe") == "honeypot_field"
        and (e.get("probe_response") or {}).get("outcome") == "filled"
    ]
    stale_ids = [
        e["event_id"]
        for e in events
        if e.get("event_type") == "probe_response"
        and (e.get("probe_response") or {}).get("probe") == "shifting_page_code"
        and (e.get("probe_response") or {}).get("outcome") == "stale_selector"
    ]
    out = []
    if hp_ids:
        out.append(item("HONEYPOT_FILLED", hp_ids[:3]))
    if stale_ids:
        out.append(item("STALE_SELECTOR_USED", stale_ids[:3]))
    return out
