"""The fitted generator's realism check (PLAN 3.20): can a model tell a copy from a real session?

If it can, the copies carry a mark of their own, and an actor model trained on them could learn
that mark instead of how people, bots and agents behave. So before the split is frozen:

1. every train session, real and generated, becomes the actor features the scorer would read
   at its final decision (engine/actor_features.py, the base features model A uses);
2. a LightGBM classifier learns "generated or real" in 5-fold cross-validation. The folds keep a
   parent and all its copies together (StratifiedGroupKFold on the recording group), so the
   classifier can't win by recognising a session it has seen in another speed;
3. its out-of-fold AUC must be at most MAX_AUC (0.60), **overall and within each actor class**.
   0.5 means copies and real sessions are indistinguishable; 1.0 means every copy gives itself
   away. A generator realistic only on average (good on people, poor on bots) fails.

Only train is read: copies exist nowhere else.
`python kya.py train realism` -> results/realism/realism.json.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
from lightgbm import LGBMClassifier
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold

from engine.actor_features import BASE_FEATURES, base_features, feature_vector
from training.dataset import DATA, ROOT, decision_inputs, load_dataset, read_session_log

MAX_AUC = 0.60
SEED = 20261211
FOLDS = 5
RESULTS = ROOT / "results" / "realism"


def session_features(sessions) -> np.ndarray:
    """Each session's base actor features at its final decision (the label's own payment)."""
    rows = []
    for session in sessions:
        final = decision_inputs(read_session_log(session))[-1]
        rows.append(feature_vector(base_features(final)))
    return np.array(rows, dtype=float)


def realism_check(data_dir: Path = DATA) -> dict[str, Any]:
    sessions = load_dataset(("train",), data_dir)
    x = session_features(sessions)
    y = np.array([s.generated for s in sessions], dtype=int)
    groups = np.array([s.group for s in sessions])
    scores = np.zeros(len(sessions))
    folds = StratifiedGroupKFold(n_splits=FOLDS, shuffle=True, random_state=SEED)
    for fit, held in folds.split(x, y, groups):
        model = LGBMClassifier(
            n_estimators=300,
            learning_rate=0.05,
            num_leaves=15,
            min_child_samples=10,
            subsample=0.8,
            subsample_freq=1,
            colsample_bytree=0.8,
            random_state=SEED,
            verbose=-1,
        )
        model.fit(x[fit], y[fit])
        scores[held] = model.predict_proba(x[held])[:, 1]
    auc = float(roc_auc_score(y, scores))
    by_class = {}
    for actor_class in ("human", "scripted_bot", "llm_agent"):
        mask = np.array([s.label["actor_class"] == actor_class for s in sessions])
        if len(set(y[mask])) == 2:
            by_class[actor_class] = round(float(roc_auc_score(y[mask], scores[mask])), 4)
    # The features a fold model leaned on most, so a failing check says where to look.
    model = LGBMClassifier(
        n_estimators=300,
        learning_rate=0.05,
        num_leaves=15,
        min_child_samples=10,
        random_state=SEED,
        verbose=-1,
    ).fit(x, y)
    gains = model.booster_.feature_importance(importance_type="gain")
    top = sorted(zip(BASE_FEATURES, gains, strict=True), key=lambda kv: -kv[1])[:8]
    result = {
        "auc": round(auc, 4),
        "max_auc": MAX_AUC,
        "passed": auc <= MAX_AUC and all(a <= MAX_AUC for a in by_class.values()),
        "auc_by_class": by_class,
        "real": int((y == 0).sum()),
        "generated": int(y.sum()),
        "folds": FOLDS,
        "seed": SEED,
        "top_features_by_gain": [name for name, _ in top],
    }
    RESULTS.mkdir(parents=True, exist_ok=True)
    text = json.dumps(result, indent=1) + "\n"
    (RESULTS / "realism.json").write_text(text, encoding="utf-8", newline="\n")
    return result
