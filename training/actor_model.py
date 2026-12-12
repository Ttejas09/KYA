"""Actor model A (design p.13, PLAN 2.8): who is driving, from the base-schema features alone.

A LightGBM classifier over the 31 base features (engine/actor_features.py) that gives the three
class probabilities: human, scripted bot, LLM agent. Model B (PLAN 3.2) adds the extended
features; the engine picks A or B by what the log contains.

How it is trained (`python kya.py train actor-a`):
1. **Samples are decisions.** The scorer decides at every payment, on what had arrived by then,
   and at the last event of a visit with no payment (training/dataset.py, `decision_inputs`).
   Each decision is one sample with its session's class, weighted 1 / (decisions in the
   session) so a session with three payments counts once, and by class so the 148 people count
   as much as the 525 bots.
2. **Settings chosen for frameworks the model never saw.** Each setting in GRID is scored two
   ways: (a) its log loss in 5-fold cross-validation on train, with folds that keep a recording
   group together (a run, or volunteers sharing a customer) and a parent with its copies,
   scored on the held-out **real** sessions; (b) its mean recall in the leave-one-framework-out
   folds inside train + validation (design p.26): trained without one framework, how often is
   that framework's class still named? Of the settings whose (a) is within CV_SLACK of the
   best, those whose (b) is within RECALL_TIE of the best are ties, and the tie with the best
   (a) is kept: the test split holds out a whole framework (the screenshot reader), so
   recognising the unseen is what test asks, but (b) moves by about one session per framework
   for every 0.02, so smaller gaps are noise and in-distribution quality decides. (The first
   rule took the single best (b); golden G10 showed it had picked, by 0.008, the setting that
   leans hardest on the automation flag.) Validation takes part in (b), as tuning may
   (AGENTS.md invariant 6); test plays no part.
3. **The final fit** uses all of train with that setting.
4. **Calibration on validation** (design p.13): one temperature T that divides the model's log
   odds, chosen to minimise the log loss of validation's decisions, within [1, 8]. With 78
   validation sessions one number can't overfit where a per-class isotonic curve could; T may
   only soften the model, never sharpen it, because a validation split the model gets entirely
   right would otherwise push T towards certainty the data can't show. Dividing by T never
   changes which class is most likely, so validation accuracy is unaffected by it.
5. **Reports:** validation metrics (accuracy, macro F1, per-class recall, confusion matrix,
   log loss and calibration error before and after T); the leave-one-framework-out folds inside
   train + validation (design p.26): train without one framework, then ask the model about that
   framework's sessions; and the features the model leaned on.

Never reads test. Fixed seeds, one thread, deterministic LightGBM: the same data gives the same
model on every laptop. Writes models/actor_a/ (model.txt, model.json, MODEL_CARD.md) and
results/actor_a/metrics.json.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import math
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import lightgbm
import numpy as np
import sklearn
from lightgbm import LGBMClassifier
from sklearn.metrics import confusion_matrix, f1_score, log_loss
from sklearn.model_selection import StratifiedGroupKFold

from engine.actor_features import BASE_FEATURES
from engine.actor_model import model_inputs
from training.dataset import DATA, ROOT, Session, decision_inputs, load_dataset, read_session_log

MODEL_VERSION = "actor_a-1.0.0"
CLASSES = ("human", "scripted_bot", "llm_agent")
SEED = 20261211
FOLDS = 5
MODEL_DIR = ROOT / "models" / "actor_a"
RESULTS = ROOT / "results" / "actor_a"
# Settings tried in step 2. Small trees and strong row limits: 300 real train sessions. Low
# column sampling makes each tree use other features, so no single framework's tell (a declared
# automation flag) carries the whole model.
GRID = {
    "num_leaves": (4, 15),
    "min_child_samples": (20, 40),
    "colsample_bytree": (0.15, 0.3, 0.8),
    "n_estimators": (200, 500),
}
CV_SLACK = 0.05  # a setting may lose this much CV log loss to the best and still be chosen
RECALL_TIE = 0.02  # unseen-framework recall gaps smaller than this are about one session: ties
TEMPERATURE_RANGE = (1.0, 8.0)
FIXED = {
    "learning_rate": 0.03,
    "subsample": 0.8,
    "subsample_freq": 1,
    "reg_lambda": 1.0,
    "random_state": SEED,
    "n_jobs": 1,
    "deterministic": True,
    "force_row_wise": True,
    "verbose": -1,
}


@dataclass(frozen=True)
class ActorSpec:
    """Which actor model is trained: its features, and where its files go. Model A reads every
    decision; model B (training/actor_b.py) only those whose log carries extended telemetry,
    because the engine uses B only there (engine/actor_model.py `model_inputs`)."""

    name: str  # "A" or "B"
    version: str
    features: tuple[str, ...]
    command: str
    model_dir: Path
    results: Path
    extended_only: bool


SPEC_A = ActorSpec("A", MODEL_VERSION, BASE_FEATURES, "actor-a", MODEL_DIR, RESULTS, False)


@dataclass
class Samples:
    """One row per decision: features, class index, weight, and whose session it is."""

    x: np.ndarray
    y: np.ndarray
    weight: np.ndarray
    session: np.ndarray  # index into the sessions list
    group: np.ndarray
    real: np.ndarray  # False for a generated copy's decisions


def build_samples(sessions: list[Session], spec: ActorSpec = SPEC_A) -> Samples:
    """One row per decision the model would score. Model B skips decisions with no extended
    telemetry (a plain-HTTP bot, a base-only log): the engine gives those to model A."""
    kept: list[tuple[int, Session, list[list[float]]]] = []
    for index, session in enumerate(sessions):
        rows_here = []
        for events in decision_inputs(read_session_log(session)):
            row, extended = model_inputs(events, spec.features)
            if extended or not spec.extended_only:
                rows_here.append(row)
        if rows_here:
            kept.append((index, session, rows_here))
    rows, ys, weights, owners, groups, real = [], [], [], [], [], []
    per_class = Counter(session.label["actor_class"] for _, session, _ in kept)
    class_weight = {c: len(kept) / (len(CLASSES) * per_class[c]) for c in per_class}
    for index, session, decisions in kept:
        actor_class = session.label["actor_class"]
        for row in decisions:
            rows.append(row)
            ys.append(CLASSES.index(actor_class))
            weights.append(class_weight[actor_class] / len(decisions))
            owners.append(index)
            groups.append(session.group)
            real.append(not session.generated)
    return Samples(
        np.array(rows, dtype=float),
        np.array(ys),
        np.array(weights),
        np.array(owners),
        np.array(groups),
        np.array(real),
    )


def subset(samples: Samples, mask: np.ndarray) -> Samples:
    return Samples(*(getattr(samples, f)[mask] for f in Samples.__dataclass_fields__))


def fit(samples: Samples, params: dict[str, Any]) -> LGBMClassifier:
    model = LGBMClassifier(objective="multiclass", **FIXED, **params)
    return model.fit(samples.x, samples.y, sample_weight=samples.weight)


def grid_settings() -> list[dict[str, Any]]:
    keys = list(GRID)
    return [dict(zip(keys, values, strict=True)) for values in itertools.product(*GRID.values())]


def choose_settings(
    train: Samples, both: Samples, frameworks: np.ndarray
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Step 2: near-best grouped-CV log loss on train, then best unseen-framework recall."""
    folds = list(
        StratifiedGroupKFold(n_splits=FOLDS, shuffle=True, random_state=SEED).split(
            train.x, train.y, train.group
        )
    )
    scores = []
    for params in grid_settings():
        held_probs, held_y, held_w = [], [], []
        for fit_idx, held_idx in folds:
            model = fit(subset(train, np.isin(np.arange(len(train.y)), fit_idx)), params)
            held = held_idx[train.real[held_idx]]
            held_probs.append(model.predict_proba(train.x[held]))
            held_y.append(train.y[held])
            held_w.append(train.weight[held])
        probs, y, w = np.vstack(held_probs), np.concatenate(held_y), np.concatenate(held_w)
        loss = log_loss(y, probs, sample_weight=w, labels=list(range(len(CLASSES))))
        unseen = framework_recall(both, frameworks, params)
        scores.append(
            {
                **params,
                "cv_log_loss": round(float(loss), 4),
                "unseen_framework_recall": round(float(np.mean(list(unseen.values()))), 4),
            }
        )
    best_loss = min(s["cv_log_loss"] for s in scores)
    near = [s for s in scores if s["cv_log_loss"] <= best_loss + CV_SLACK]
    best_recall = max(s["unseen_framework_recall"] for s in near)
    ties = [s for s in near if s["unseen_framework_recall"] >= best_recall - RECALL_TIE]
    best = min(ties, key=lambda s: s["cv_log_loss"])
    return {k: best[k] for k in GRID}, scores


def framework_recall(
    samples: Samples, frameworks: np.ndarray, params: dict[str, Any]
) -> dict[str, float]:
    """For each framework: trained without it, the share of its real sessions named rightly."""
    out = {}
    for framework in sorted(set(frameworks) - {None}):
        held = frameworks == framework
        model = fit(subset(samples, ~held), params)
        part = subset(samples, held & samples.real)
        final_probs, final_y = session_level(model.predict_proba(part.x), part)
        out[framework] = float((final_probs.argmax(axis=1) == final_y).mean())
    return out


def with_temperature(probs: np.ndarray, temperature: float) -> np.ndarray:
    """Divide log probabilities by T and renormalise: T > 1 softens, T < 1 sharpens."""
    logits = np.log(np.clip(probs, 1e-12, 1.0)) / temperature
    logits -= logits.max(axis=1, keepdims=True)
    out = np.exp(logits)
    return out / out.sum(axis=1, keepdims=True)


def fit_temperature(probs: np.ndarray, y: np.ndarray, weight: np.ndarray) -> float:
    """The T in TEMPERATURE_RANGE (log-spaced, then refined) with the lowest validation loss."""
    labels = list(range(len(CLASSES)))

    def loss(t: float) -> float:
        return log_loss(y, with_temperature(probs, t), sample_weight=weight, labels=labels)

    low, high = TEMPERATURE_RANGE
    grid = np.exp(np.linspace(math.log(low), math.log(high), 61))
    best = min(grid, key=loss)
    fine = np.exp(np.linspace(math.log(best) - 0.04, math.log(best) + 0.04, 17))
    return float(min((t for t in fine if low <= t <= high), key=loss, default=best))


def calibration_error(probs: np.ndarray, y: np.ndarray, weight: np.ndarray, bins: int = 10):
    """Expected calibration error of the top class: |confidence - accuracy| per bin, weighted by
    each bin's share of the decisions."""
    top, hit = probs.max(axis=1), probs.argmax(axis=1) == y
    total, error = weight.sum(), 0.0
    edges = np.linspace(0, 1, bins + 1)
    for low, high in zip(edges[:-1], edges[1:], strict=True):
        mask = (top > low) & (top <= high)
        if mask.any():
            w = weight[mask]
            gap = abs(np.average(top[mask], weights=w) - np.average(hit[mask], weights=w))
            error += w.sum() / total * gap
    return round(float(error), 4)


def session_level(probs: np.ndarray, samples: Samples) -> tuple[np.ndarray, np.ndarray]:
    """Each session's answer at its final decision (the label's own payment)."""
    last: dict[int, int] = {}
    for row, owner in enumerate(samples.session):
        last[int(owner)] = row
    rows = np.array(sorted(last.values()))
    return probs[rows], samples.y[rows]


def metrics(probs: np.ndarray, samples: Samples) -> dict[str, Any]:
    labels = list(range(len(CLASSES)))
    final_probs, final_y = session_level(probs, samples)
    predicted = final_probs.argmax(axis=1)
    matrix = confusion_matrix(final_y, predicted, labels=labels)
    recall = {
        c: round(float(matrix[i, i] / matrix[i].sum()), 4) if matrix[i].sum() else None
        for i, c in enumerate(CLASSES)
    }
    return {
        "sessions": int(len(final_y)),
        "decisions": int(len(samples.y)),
        "accuracy": round(float((predicted == final_y).mean()), 4),
        "macro_f1": round(float(f1_score(final_y, predicted, average="macro", labels=labels)), 4),
        "recall": recall,
        "confusion_matrix": {
            "rows_true_cols_predicted": list(CLASSES),
            "counts": matrix.tolist(),
        },
        "log_loss_per_decision": round(
            float(log_loss(samples.y, probs, sample_weight=samples.weight, labels=labels)), 4
        ),
        "calibration_error": calibration_error(probs, samples.y, samples.weight),
    }


def leave_one_framework_out(
    sessions: list[Session], samples: Samples, params: dict[str, Any]
) -> dict[str, Any]:
    """Design p.26: train on train + validation without one framework, then ask about it."""
    framework_of = np.array([sessions[i].label["framework"] for i in samples.session])
    frameworks = sorted({f for f in framework_of if f})
    out = {}
    for framework in frameworks:
        held = framework_of == framework
        model = fit(subset(samples, ~held), params)
        part = subset(samples, held & samples.real)
        final_probs, final_y = session_level(model.predict_proba(part.x), part)
        predicted = Counter(CLASSES[i] for i in final_probs.argmax(axis=1))
        true_class = CLASSES[int(final_y[0])]
        out[framework] = {
            "true_class": true_class,
            "sessions": int(len(final_y)),
            "recall": round(predicted[true_class] / len(final_y), 4),
            "predicted": dict(sorted(predicted.items())),
        }
    return out


def data_digest(data_dir: Path) -> str:
    """The SHA-256 of SPLITS.json, which holds every session file's own hash."""
    return hashlib.sha256((data_dir / "splits" / "SPLITS.json").read_bytes()).hexdigest()


def train_actor_a(data_dir: Path = DATA) -> dict[str, Any]:
    return train_actor(SPEC_A, data_dir)


def train_actor(spec: ActorSpec, data_dir: Path = DATA) -> dict[str, Any]:
    sessions = load_dataset(("train", "validation"), data_dir)  # never test (invariant 6)
    train = [s for s in sessions if s.split == "train"]
    validation = [s for s in sessions if s.split == "validation"]
    train_samples = build_samples(train, spec)
    validation_samples = build_samples(validation, spec)
    both = train + validation
    both_samples = build_samples(both, spec)
    frameworks = np.array([both[i].label["framework"] for i in both_samples.session])

    params, grid_scores = choose_settings(train_samples, both_samples, frameworks)
    model = fit(train_samples, params)
    raw = model.predict_proba(validation_samples.x)
    temperature = fit_temperature(raw, validation_samples.y, validation_samples.weight)
    calibrated = with_temperature(raw, temperature)

    lofo = leave_one_framework_out(both, both_samples, params)
    gains = model.booster_.feature_importance(importance_type="gain")
    importance = sorted(zip(spec.features, gains, strict=True), key=lambda kv: -kv[1])

    report = {
        "model_version": spec.version,
        "data_digest": data_digest(data_dir),
        "train": {
            "sessions": len(set(train_samples.session.tolist())),
            "real": len(set(train_samples.session[train_samples.real].tolist())),
            "generated": len(set(train_samples.session[~train_samples.real].tolist())),
            "decisions": int(len(train_samples.y)),
            "by_class": dict(
                Counter(train[i].label["actor_class"] for i in set(train_samples.session.tolist()))
            ),
        },
        "chosen_settings": params,
        "temperature": round(temperature, 4),
        "validation_before_calibration": metrics(raw, validation_samples),
        "validation": metrics(calibrated, validation_samples),
        "leave_one_framework_out": lofo,
        "top_features_by_gain": [name for name, _ in importance[:12]],
        "grid": grid_scores,
        "versions": {
            "lightgbm": lightgbm.__version__,
            "scikit-learn": sklearn.__version__,
            "numpy": np.__version__,
        },
    }
    write_model(spec, model, temperature, params, report)
    return {k: v for k, v in report.items() if k != "grid"}


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def write_model(
    spec: ActorSpec,
    model: LGBMClassifier,
    temperature: float,
    params: dict[str, Any],
    report: dict[str, Any],
) -> None:
    booster_text = model.booster_.model_to_string()
    write_text(spec.model_dir / "model.txt", booster_text)
    meta = {
        "model_version": spec.version,
        "classes": list(CLASSES),
        "features": list(spec.features),
        "temperature": round(temperature, 6),
        "settings": params | {k: v for k, v in FIXED.items() if k != "verbose"},
        "data_digest": report["data_digest"],
        "model_sha256": hashlib.sha256(booster_text.encode("utf-8")).hexdigest(),
    }
    write_text(spec.model_dir / "model.json", json.dumps(meta, indent=1) + "\n")
    write_text(spec.results / "metrics.json", json.dumps(report, indent=1) + "\n")
    write_text(spec.model_dir / "MODEL_CARD.md", model_card(meta, report, spec))


CARD_SCOPE = {
    "A": "from the brief's\nsix base event types only (design p.12-13, PLAN 2.8)",
    "B": (
        "from the base\nfeatures plus the extended browser telemetry (pointer paths, scrolls,"
        " how each field was\nfilled; design p.13, PLAN 3.2), on decisions whose log carries"
        " that telemetry"
    ),
}
CARD_FEATURES = {
    "A": "the 31 base features of engine/actor_features.py",
    "B": "the 31 base and 11 extended features of engine/actor_features.py",
}


def model_card(meta: dict[str, Any], report: dict[str, Any], spec: ActorSpec = SPEC_A) -> str:
    v, before = report["validation"], report["validation_before_calibration"]
    lofo_rows = "\n".join(
        f"| {fw} | {r['true_class']} | {r['sessions']} | {r['recall']:.3f} | "
        + ", ".join(f"{k} {n}" for k, n in r["predicted"].items())
        + " |"
        for fw, r in report["leave_one_framework_out"].items()
    )
    matrix = v["confusion_matrix"]["counts"]
    matrix_rows = "\n".join(
        f"| {CLASSES[i]} | " + " | ".join(str(n) for n in row) + " |"
        for i, row in enumerate(matrix)
    )
    t, r = report["train"], v["recall"]
    recall = f"{r['human']} / {r['scripted_bot']} / {r['llm_agent']}"
    losses = f"{before['log_loss_per_decision']} / {v['log_loss_per_decision']}"
    errors = f"{before['calibration_error']} / {v['calibration_error']}"
    return f"""# Model card: actor model {spec.name} ({meta["model_version"]})

Who is driving a banking session (a person, a scripted bot or an AI agent), {CARD_SCOPE[spec.name]}.
Generated by `python kya.py train {spec.command}` (training/actor_model.py); do not edit by hand.

## Intended use

The actor lane of the KYA scorer: class probabilities for `agent_class`, the mixed-session rule
and policy (an agent with no mandate). Being an agent is never a penalty by itself; the class
never triggers a block alone (AGENTS.md invariant 12). The engine uses model B when the log
carries extended telemetry and model A otherwise; the conformal novelty score over their class
probabilities (models/novelty/) flags sessions unlike training.

## Data

- Split digest (SHA-256 of data/splits/SPLITS.json): `{meta["data_digest"]}`
- Train: {t["sessions"]} sessions ({t["real"]} real, {t["generated"]} fitted-generator copies),
  {t["decisions"]} decisions; by class {t["by_class"]}.
- Validation: {v["sessions"]} real sessions, {v["decisions"]} decisions (calibration only).
- Test: never read.
- Features: {CARD_FEATURES[spec.name]} (behaviour only; no identity
  field, invariant 7). Missing features are NaN, which LightGBM treats as missing.

## Training

- LightGBM {report["versions"]["lightgbm"]} multiclass; seed {SEED}, one thread, deterministic.
- Settings: of {len(report["grid"])} tried, those within {CV_SLACK} of the best 5-fold grouped
  cross-validation log loss on train (parents kept with their copies, scored on real sessions);
  of those, the ones within {RECALL_TIE} of the best mean recall on frameworks left out of
  training (train + validation); of those, the best cross-validation log loss:
  `{json.dumps(report["chosen_settings"])}`, plus learning rate 0.03, 80% of rows, L2 1.0.
- Decisions weighted so each session counts once and each class equally.
- Calibration: temperature T = {report["temperature"]} fitted on validation within [1, 8]
  (it may soften, never sharpen; argmax unchanged).
- Model file SHA-256: `{meta["model_sha256"]}`

## Validation (real sessions, final decision of each)

| Metric | Value |
|---|---|
| Accuracy | {v["accuracy"]:.3f} |
| Macro F1 | {v["macro_f1"]:.3f} |
| Recall: human / scripted bot / LLM agent | {recall} |
| Log loss per decision, before / after T | {losses} |
| Calibration error (top class), before / after T | {errors} |

Confusion matrix (rows true, columns predicted: human, scripted bot, LLM agent):

| True | human | scripted_bot | llm_agent |
|---|---|---|---|
{matrix_rows}

The log loss and calibration error after T are measured on the same validation split T was
fitted on, so they are optimistic; accuracy, F1 and recall don't depend on T.

## Leave one framework out (train + validation)

Trained without one framework, then asked about that framework's real sessions (design p.26).

| Held out | True class | Sessions | Recall | Predicted |
|---|---|---|---|---|
{lofo_rows}

## What it leans on

Top features by gain: {", ".join(report["top_features_by_gain"])}.

## Limits

- Every agent session in the data ran at mimicry level 0; levels 1-3 (PLAN 4.1) may fool it.
  The design point: authority and allegiance still stop the fraud (p.13).
- The screenshot-reading framework is held out of train and validation entirely (test only).
- Volunteers used 4 laptops and every run the lead's; environment features (window size,
  automation flag) may carry some of that, not only behaviour.
- Fitted-generator copies add timing variety only (realism AUC 0.572, bots 0.608).
"""
