"""The novelty score (design p.13, p.20; PLAN 3.3): is this session unlike anything in training?

How it works (split conformal prediction, the "LAC" score MAPIE uses):
1. **A conformity score.** For a session and a class, how badly the actor model's calibrated
   probabilities fit it: 1 - p(class). On the validation split (never seen in fitting) each
   decision's score for its *true* class was stored by `python kya.py train novelty`
   (training/novelty.py), sorted, one list per actor model.
2. **A p-value.** For a new session the best case is its most likely class, score
   s = 1 - max p. Its conformal p-value is the share of validation scores at least as bad:
   (1 + #{validation >= s}) / (n + 1). If the session behaves like the validation data this is
   uniform, so it is at most alpha only alpha of the time.
3. **Novelty = 1 - p-value**, in [0, 1]. The session is *novel* when the p-value is at most
   alpha: then even its most likely class is outside the conformal prediction set at
   confidence 1 - alpha, i.e. MAPIE's prediction set is empty (training checks the two agree).
   Novel sessions get the novelty floor, a step-up (p.20), and the info finding NOVEL_SESSION.
4. **Tied to the actor model it was calibrated on.** The file names each actor model's
   fingerprint; for a retrained actor model the stored scores no longer apply, so novelty is
   unavailable for it (degraded: at least a step-up, invariant 4), never a guess.

Loaded once at import (invariant 11); the content hash must match.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

MODEL_PATH = Path(__file__).resolve().parents[1] / "models" / "novelty" / "model.json"


class NoveltyUnavailable(RuntimeError):
    """No usable novelty calibration for this actor model: novelty is degraded."""


@dataclass(frozen=True)
class NoveltyModel:
    version: str
    alpha: float
    scores: dict[str, np.ndarray]  # actor model fingerprint -> sorted validation scores
    fingerprint: str = ""


def content_hash(meta: dict[str, Any]) -> str:
    body = {k: v for k, v in meta.items() if k != "content_sha256"}
    return hashlib.sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def load_novelty_model(path: Path = MODEL_PATH) -> NoveltyModel:
    if not path.is_file():
        raise NoveltyUnavailable("models/novelty/model.json is missing: run `kya.py train novelty`")
    meta = json.loads(path.read_text(encoding="utf-8"))
    if meta.get("content_sha256") != content_hash(meta):
        raise NoveltyUnavailable("models/novelty/model.json doesn't match its content hash")
    alpha = meta["alpha"]
    if not (isinstance(alpha, float) and 0 < alpha < 1):
        raise NoveltyUnavailable("alpha must be a probability")
    scores = {}
    for fingerprint, values in meta["scores"].items():
        array = np.array(values, dtype=float)
        if not len(array) or not np.all(np.isfinite(array)) or np.any(np.diff(array) < 0):
            raise NoveltyUnavailable(f"scores for {fingerprint} must be finite and sorted")
        scores[fingerprint] = array
    return NoveltyModel(meta["model_version"], alpha, scores, meta["content_sha256"][:12])


def _load_once() -> NoveltyModel | None:
    try:
        return load_novelty_model()
    except (NoveltyUnavailable, OSError, ValueError, KeyError, TypeError):
        return None  # degraded: novelty 1.0 and a step-up, never a guess


NOVELTY_MODEL = _load_once()


def conformity_score(probabilities: np.ndarray) -> float:
    """LAC score of the most likely class: 1 - max p (lower is more typical)."""
    return float(1.0 - np.max(probabilities))


def p_value(calibration: np.ndarray, score: float) -> float:
    """The share of calibration scores at least as bad as this one, with the +1 of conformal."""
    at_least = len(calibration) - int(np.searchsorted(calibration, score, side="left"))
    return (at_least + 1) / (len(calibration) + 1)


def novelty(model: NoveltyModel | None, actor_fingerprint: str, probabilities) -> float:
    """1 - p-value for these class probabilities, from the actor model that gave them."""
    if model is None:
        raise NoveltyUnavailable("no novelty model loaded")
    calibration = model.scores.get(actor_fingerprint)
    if calibration is None:
        raise NoveltyUnavailable(f"no calibration for actor model {actor_fingerprint}")
    value = 1.0 - p_value(calibration, conformity_score(np.asarray(probabilities, dtype=float)))
    if not math.isfinite(value):
        raise NoveltyUnavailable("novelty is not a number")
    return value


def is_novel(model: NoveltyModel, value: float) -> bool:
    """p-value <= alpha, i.e. the conformal prediction set at 1 - alpha is empty."""
    return 1.0 - value <= model.alpha + 1e-12
