"""The conformal novelty score (design p.13, p.20; PLAN 3.3): `python kya.py train novelty`.

What it fits and checks:
1. **Calibration scores, on validation only.** For each actor model the engine uses (A for logs
   without extended telemetry, B for logs with it), every validation decision that model would
   score is put through the trained model as the engine runs it (calibrated probabilities), and
   its conformity score 1 - p(true class) is stored, sorted (the "LAC" score). The engine turns
   a new session's 1 - max p into a conformal p-value against these (engine/novelty.py).
2. **MAPIE agrees.** MAPIE's SplitConformalClassifier, conformalized on the same validation
   decisions at confidence 1 - ALPHA, must return an empty prediction set exactly where the
   engine calls a decision novel. The agreement is counted on validation and on every
   leave-one-framework-out fold, and reported.
3. **Leave one framework out** (design p.26), the check PLAN 3.3 asks for: for each framework,
   an actor model with the chosen settings is fitted on *train* without it, conformalized on
   *validation* without it, then asked about that framework's real sessions (train +
   validation, final decision): the share flagged novel. The false-alarm control: validation
   without that framework is split in two by recording group; each half is conformalized on the
   other and its flagged share measured, so no session is scored against itself.

ALPHA (builder's choice, 0.05): a session counts as novel when even its most likely class falls
outside the 95% conformal prediction set; on data like validation that happens about 5% of the
time, and each time costs one step-up.

Never reads test. Writes models/novelty/model.json (+ MODEL_CARD.md) and
results/novelty/metrics.json.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

import mapie
import numpy as np
from lightgbm import LGBMClassifier
from mapie.classification import SplitConformalClassifier
from sklearn.base import BaseEstimator, ClassifierMixin

from engine.actor_features import ALL_FEATURES, BASE_FEATURES
from engine.actor_model import MODEL_B_DIR, MODEL_DIR, ActorModel, calibrated, load_actor_model
from engine.novelty import conformity_score, content_hash, p_value
from training.actor_b import SPEC_B
from training.actor_model import (
    CLASSES,
    SEED,
    SPEC_A,
    ActorSpec,
    Samples,
    build_samples,
    data_digest,
    subset,
    write_text,
)
from training.dataset import DATA, ROOT, load_dataset

VERSION = "novelty-1.0.0"
ALPHA = 0.05
MODEL_PATH = ROOT / "models" / "novelty" / "model.json"
RESULTS = ROOT / "results" / "novelty"


class Probabilities(BaseEstimator, ClassifierMixin):
    """Fixed class probabilities behind sklearn's interface, so MAPIE conformalizes exactly
    what the engine computes: row i of X is an index into `probs`."""

    def __init__(self, probs: np.ndarray | None = None):
        self.probs = probs
        self.classes_ = np.arange(len(CLASSES))

    def fit(self, x, y=None):
        return self

    def predict_proba(self, x):
        return self.probs[np.asarray(x, dtype=int).ravel()]

    def predict(self, x):
        return self.predict_proba(x).argmax(axis=1)


def engine_probs(model: ActorModel, x: np.ndarray) -> np.ndarray:
    raw = model.booster.predict(x, num_threads=1)
    return np.vstack([calibrated(row, model.temperature) for row in raw])


def calibration_scores(probs: np.ndarray, y: np.ndarray) -> np.ndarray:
    return np.sort(1.0 - probs[np.arange(len(y)), y])


def flags(calibration: np.ndarray, probs: np.ndarray) -> np.ndarray:
    """The engine's rule (engine/novelty.py): p-value of the most likely class <= ALPHA."""
    return np.array([p_value(calibration, conformity_score(p)) <= ALPHA + 1e-12 for p in probs])


def mapie_empty_sets(cal_probs, cal_y, probs) -> np.ndarray:
    """Where MAPIE's prediction set at confidence 1 - ALPHA is empty."""
    joined = np.vstack([cal_probs, probs])
    conformal = SplitConformalClassifier(
        estimator=Probabilities(joined), confidence_level=1 - ALPHA, conformity_score="lac"
    )
    conformal.conformalize(np.arange(len(cal_y)).reshape(-1, 1), cal_y)
    _, sets = conformal.predict_set(np.arange(len(cal_y), len(joined)).reshape(-1, 1))
    return ~sets[:, :, 0].any(axis=1)


def final_rows(samples: Samples) -> np.ndarray:
    """Each session's last decision (the label's own payment)."""
    last: dict[int, int] = {}
    for row, owner in enumerate(samples.session):
        last[int(owner)] = row
    return np.array(sorted(last.values()), dtype=int)


def fold_model(samples: Samples, settings: dict[str, Any]) -> LGBMClassifier:
    model = LGBMClassifier(objective="multiclass", verbose=-1, **settings)
    return model.fit(samples.x, samples.y, sample_weight=samples.weight)


def halves(groups: np.ndarray) -> np.ndarray:
    """Split by recording group into two halves (a fixed shuffle), so no group straddles."""
    names = sorted(set(groups.tolist()))
    order = np.random.default_rng(SEED).permutation(len(names))
    first = {names[i] for i in order[: len(names) // 2]}
    return np.array([g in first for g in groups])


def lofo(spec: ActorSpec, settings: dict, temperature: float, train, validation, both):
    """Leave one framework out: flagged share of the unseen framework vs the in-distribution
    false-alarm control, and MAPIE agreement on both."""
    tr, va, bo = (build_samples(s, spec) for s in (train, validation, both))
    fw = {name: np.array([s[i].label["framework"] for i in x.session]) for name, s, x in
          (("train", train, tr), ("validation", validation, va), ("both", both, bo))}  # fmt: skip
    out, agree, total = {}, 0, 0
    for framework in sorted({f for f in fw["both"] if f}):
        model = fold_model(subset(tr, fw["train"] != framework), settings)

        def probs_of(x, m=model):
            raw = m.predict_proba(x)
            return np.vstack([calibrated(r, temperature) for r in raw])

        cal = subset(va, fw["validation"] != framework)
        cal_probs = probs_of(cal.x)
        cal_scores = calibration_scores(cal_probs, cal.y)
        held = subset(bo, (fw["both"] == framework) & bo.real)
        held_probs = probs_of(held.x)[final_rows(held)]
        flagged = flags(cal_scores, held_probs)
        empty = mapie_empty_sets(cal_probs, cal.y, held_probs)
        agree, total = agree + int((flagged == empty).sum()), total + len(flagged)
        predicted = Counter(CLASSES[i] for i in held_probs.argmax(axis=1))
        true_class = CLASSES[int(held.y[0])]
        # Control: conformalize on one half of validation (without the framework), score the other.
        side = halves(cal.group)
        false_alarms, controls = 0, 0
        for fit_side in (True, False):
            a, b = subset(cal, side == fit_side), subset(cal, side != fit_side)
            if len(a.y) and len(b.y):
                b_probs = probs_of(b.x)[final_rows(b)]
                false_alarms += int(flags(calibration_scores(probs_of(a.x), a.y), b_probs).sum())
                controls += len(b_probs)
        out[framework] = {
            "true_class": true_class,
            "sessions": len(flagged),
            "flagged_novel": round(float(flagged.mean()), 4),
            "named_rightly": round(predicted[true_class] / len(flagged), 4),
            "caught": round(
                float(((held_probs.argmax(axis=1) == held.y[final_rows(held)]) | flagged).mean()), 4
            ),  # named rightly, or at least stepped up as novel
            "predicted": dict(sorted(predicted.items())),
            "control_flagged": round(false_alarms / controls, 4) if controls else None,
            "control_sessions": controls,
        }
    return out, agree, total


def fit_one(spec: ActorSpec, model: ActorModel, train, validation, both) -> dict[str, Any]:
    va = build_samples(validation, spec)
    probs = engine_probs(model, va.x)
    scores = calibration_scores(probs, va.y)
    in_sample = flags(scores, probs)
    agree = int((in_sample == mapie_empty_sets(probs, va.y, probs)).sum())
    meta = json.loads((spec.model_dir / "model.json").read_text("utf-8"))
    settings = {k: v for k, v in meta["settings"].items() if k != "verbose"}
    folds, fold_agree, fold_total = lofo(spec, settings, model.temperature, train, validation, both)
    return {
        "actor_model": f"{model.version} ({model.fingerprint})",
        "fingerprint": model.fingerprint,
        "validation_decisions": len(va.y),
        "scores": [round(float(s), 12) for s in scores],
        "threshold_score": float(np.quantile(scores, 1 - ALPHA, method="higher")),
        "validation_flagged_in_sample": round(float(in_sample.mean()), 4),
        "mapie_agreement": f"{agree + fold_agree} / {len(in_sample) + fold_total}",
        "leave_one_framework_out": folds,
    }


def train_novelty(data_dir: Path = DATA) -> dict[str, Any]:
    sessions = load_dataset(("train", "validation"), data_dir)  # never test (invariant 6)
    train = [s for s in sessions if s.split == "train"]
    validation = [s for s in sessions if s.split == "validation"]
    both = train + validation
    models = {
        "A": (SPEC_A, load_actor_model(MODEL_DIR, BASE_FEATURES)),
        "B": (SPEC_B, load_actor_model(MODEL_B_DIR, ALL_FEATURES)),
    }
    per_model = {
        name: fit_one(spec, model, train, validation, both)
        for name, (spec, model) in models.items()
    }
    meta = {
        "model_version": VERSION,
        "alpha": ALPHA,
        "conformity_score": "lac: 1 - p(class); a session's score is 1 - max p",
        "scores": {r["fingerprint"]: r["scores"] for r in per_model.values()},
        "actor_models": {r["fingerprint"]: r["actor_model"] for r in per_model.values()},
        "data_digest": data_digest(data_dir),
    }
    meta["content_sha256"] = content_hash(meta)
    report = {
        "model_version": VERSION,
        "alpha": ALPHA,
        "mapie": mapie.__version__,
        "models": {
            name: {k: v for k, v in r.items() if k != "scores"} for name, r in per_model.items()
        },
    }
    write_text(MODEL_PATH, json.dumps(meta, indent=1) + "\n")
    write_text(RESULTS / "metrics.json", json.dumps(report, indent=1) + "\n")
    write_text(MODEL_PATH.parent / "MODEL_CARD.md", model_card(report))
    return report


def model_card(report: dict[str, Any]) -> str:
    rows = []
    for name, r in report["models"].items():
        for fw, f in r["leave_one_framework_out"].items():
            rows.append(
                f"| {name} | {fw} | {f['true_class']} | {f['sessions']} | {f['named_rightly']:.2f} "
                f"| {f['flagged_novel']:.2f} | {f['caught']:.2f} | {f['control_flagged']} |"
            )
    models = "\n".join(
        f"- Model {n}: {r['actor_model']}, {r['validation_decisions']} validation decisions, "
        f"threshold score {r['threshold_score']:.4g}; MAPIE agreement {r['mapie_agreement']}."
        for n, r in report["models"].items()
    )
    return f"""# Model card: conformal novelty ({report["model_version"]})

Is a session unlike anything seen in training (design p.13, p.20; PLAN 3.3)? Generated by
`python kya.py train novelty` (training/novelty.py); do not edit by hand.

## Method

Split conformal prediction over the actor model's calibrated class probabilities, with the LAC
conformity score 1 - p(class) (MAPIE {report["mapie"]}). Calibration scores: every validation
decision's 1 - p(true class), one sorted list per actor model. A new session's p-value is the
share of calibration scores at least as large as its 1 - max p (with conformal's +1); novelty =
1 - p-value; novel when the p-value is at most alpha = {report["alpha"]}, i.e. MAPIE's
prediction set at confidence {1 - report["alpha"]:.2f} is empty. Novel sessions get the novelty
floor (a step-up).

{models}

## Leave one framework out (train without it, conformalize on validation without it)

"Named" = the unseen framework's real sessions given their true class; "flagged" = novel;
"caught" = either (named rightly, or stepped up as novel); "control" = the flagged share of
in-distribution validation sessions (conformalized on the other half by recording group): the
false-alarm rate.

| Model | Held out | True class | Sessions | Named | Flagged | Caught | Control |
|---|---|---|---|---|---|---|---|
{chr(10).join(rows)}

## Limits

- A softmax-based score flags sessions the model is *unsure* about; an unseen framework the
  model confidently names as another class is not flagged (see the table).
- Calibration on {sum(r["validation_decisions"] for r in report["models"].values())} validation
  decisions in all: p-values move in steps of about 1/(n + 1).
- Every agent session ran at mimicry level 0.
"""
