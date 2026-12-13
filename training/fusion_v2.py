"""Fusion retrained on dataset v2, behind a gate (decisions/batch-b2.md §6): `kya.py train
fusion --dataset v2` -> models/fusion_v2/, results/fusion_v2/. models/fusion/ is never written.

Why only fusion: batch B2 adds hijacked agents, and a hijack changes whose instructions the agent
follows, not who is driving; actor models A and B and the novelty score stay frozen.

How it works:
1. **The v2 replay.** v1's train and validation plus B2's, through one store in time order, the
   seed folding B2's edits after B1's (jobs/state_seed `later`). Fit and calibrate exactly as
   fusion-1.0.0 was (training/fusion.py), on v2 train and v2 validation.
2. **v1 unchanged.** v1's train and validation are also replayed alone, with v1's seed, as
   fusion-1.0.0 was trained. Every v1 decision, train and validation, must come out of the v2
   replay with the same evidence and action (B2 is later in time; only its seed edits could
   reach back). Any difference is counted and reported. Cross-validation groups a card's runs
   together (training/dataset.py). Once v2's test has been read, this refuses to run.
3. **The gate, fixed before any result was seen.** fusion-1.0.0's isotonic map was fitted on v1
   validation, so calibrated numbers there flatter it, and the new map flatters itself on v2
   validation. So the gate compares the models before calibration (weights only), where
   neither has seen validation:
   - G1: ROC-AUC on v1 validation, new >= old - 0.01 (no worse on what v1 was judged on);
   - G2: ROC-AUC on B2 validation (sessions neither model touched), new >= old;
   - G3: ROC-AUC on all of v2 validation, new >= old.
   Calibrated metrics are reported beside them, marked in-sample. The single verdict is v2's
   test split, judged once after v2 is frozen; v1's frozen test result is never replaced
   unless that verdict wins.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import sklearn

from engine.fusion import MODEL_PATH
from training.dataset import DATA, ROOT, load_dataset
from training.fusion import (
    ABLATIONS,
    CODES,
    KINDS,
    Fitted,
    Table,
    build_table,
    cheapest_actions,
    choose_strength,
    code_counts,
    data_digest,
    engine_p,
    fit_and_calibrate,
    metrics,
    model_meta,
    raw_log_odds,
    reliability_plot,
    reliability_points,
    sigmoid,
    validation_metrics,
    write_model,
)
from training.replay import Decision, replay, seed_writes

MODEL_VERSION = "fusion-2.0.0"
MODEL_DIR = ROOT / "models" / "fusion_v2"
RESULTS = ROOT / "results" / "fusion_v2"
TEST_READ = RESULTS / "test.json"  # written by evaluation/v2_test.py, once
G1_TOLERANCE = 0.01


def frozen_model(path: Path = MODEL_PATH) -> Fitted:
    """fusion-1.0.0 as the engine reads it, in training's shape (a code it lacks weighs 0)."""
    meta = json.loads(path.read_text(encoding="utf-8"))
    return Fitted(
        strength=meta["strength"],
        baselines=np.array([meta["baselines"][k] for k in KINDS]),
        weights=np.array([meta["weights"].get(c, 0.0) for c in CODES]),
        cal_x=meta["calibration"]["x"],
        cal_y=meta["calibration"]["y"],
        low=meta["p_bounds"][0],
        high=meta["p_bounds"][1],
    )


def both_metrics(fitted: Fitted, table: Table) -> dict[str, Any]:
    raw = sigmoid(raw_log_odds(table, fitted.baselines, fitted.weights))
    calibrated = engine_p(fitted, table)
    return {"before_calibration": metrics(raw, table), "calibrated": metrics(calibrated, table)}


def evidence(decision: Decision) -> tuple:
    """What a decision rested on: its codes in ledger order and its action."""
    return tuple(i["code"] for i in decision.lanes.ledger), decision.action


def in_b2(decision: Decision, data_dir: Path) -> bool:
    return decision.session.log_path.parent.parent == data_dir / "b2"


def gate(old: dict[str, dict], new: dict[str, dict]) -> dict[str, Any]:
    def auc(m: dict[str, dict], part: str) -> float:
        return m[part]["before_calibration"]["auc"]

    checks = {
        "G1 v1 validation, new >= old - 0.01": auc(new, "v1 validation")
        >= auc(old, "v1 validation") - G1_TOLERANCE,
        "G2 B2 validation, new >= old": auc(new, "B2 validation") >= auc(old, "B2 validation"),
        "G3 v2 validation, new >= old": auc(new, "v2 validation") >= auc(old, "v2 validation"),
    }
    return {"checks": checks, "passed": all(checks.values())}


def train_fusion_v2(data_dir: Path = DATA, progress: bool = True) -> dict[str, Any]:
    if TEST_READ.exists():  # the model judged on v2's test is the one kept: no retrain after
        raise RuntimeError(f"{TEST_READ.relative_to(ROOT)} exists: v2's test was read already")
    sessions = load_dataset(("train", "validation"), data_dir, version="2")
    result = replay(sessions, seed_writes(data_dir=data_dir, later=(data_dir / "b2",)), progress)
    train = build_table([d for d in result.decisions if d.session.split == "train"])
    v2_val = [d for d in result.decisions if d.session.split == "validation"]
    validation = build_table(v2_val)
    strength, cv_scores = choose_strength(train)
    fitted = fit_and_calibrate(train, validation, strength)

    v1_sessions = load_dataset(("train", "validation"), data_dir, version="1")
    v1_result = replay(v1_sessions, seed_writes(data_dir=data_dir), progress)
    v1_val = [d for d in v1_result.decisions if d.session.split == "validation"]
    # Every v1 decision, train too (the fit learns from those): B2's seed edits must not reach
    # back (a renumbered bill applies to the customer's whole history).
    in_v2 = {(d.session.session_id, d.index): evidence(d) for d in result.decisions}
    changed = sorted(
        f"{d.session.split}:{d.session.session_id}#{d.index}"
        for d in v1_result.decisions
        if in_v2.get((d.session.session_id, d.index)) != evidence(d)
    )
    parts = {
        "v1 validation": build_table(v1_val),
        "B2 validation": build_table([d for d in v2_val if in_b2(d, data_dir)]),
        "v2 validation": validation,
    }
    ablations = {"without fitted-generator copies": validation_metrics(
        fit_and_calibrate(train.rows(train.real), validation, strength), validation)}  # fmt: skip
    for name, codes in ABLATIONS.items():
        cut = fit_and_calibrate(train.without(codes), validation.without(codes), strength)
        ablations[name] = validation_metrics(cut, validation.without(codes))
    old_model = frozen_model()
    old = {name: both_metrics(old_model, table) for name, table in parts.items()}
    new = {name: both_metrics(fitted, table) for name, table in parts.items()}

    report = {
        "model_version": MODEL_VERSION,
        "data_digest": data_digest(data_dir),  # v1's split, which v2 is built on
        "split_file": "data/splits_v2/SPLITS.json",
        "v2_split_sha256": data_digest_v2(data_dir),
        "replay": {"decisions": len(result.decisions), "skipped": dict(result.skipped)},
        "train": {
            "decisions": int(len(train.y)),
            "real": int(train.real.sum()),
            "fraud": int(train.y.sum()),
            "by_kind": {k: int(train.kind[:, i].sum()) for i, k in enumerate(KINDS)},
        },
        "strength": strength,
        "cross_validation_log_loss": cv_scores,
        "validation": both_metrics(fitted, validation)
        | {"cheapest_action": cheapest_actions(engine_p(fitted, validation), validation)},
        "v1_decisions_changed_by_b2": {
            "of": len(v1_result.decisions),
            "count": len(changed),
            "first": changed[:5],
        },
        "comparison": {"fusion-1.0.0": old, MODEL_VERSION: new},
        "calibrated_is_in_sample": "fusion-1.0.0 on v1 validation; fusion-2.0.0 on v2 validation",
        "gate": gate(old, new),
        "ablations": ablations,
        "code_counts_train_real": code_counts(train),
        "versions": {"scikit-learn": sklearn.__version__, "numpy": np.__version__},
    }
    write_model(model_meta(fitted, report, MODEL_VERSION), report, MODEL_DIR, RESULTS)
    p = engine_p(fitted, validation)
    raw = sigmoid(raw_log_odds(validation, fitted.baselines, fitted.weights))
    curves = {
        "Before calibration": reliability_points(raw, validation.y, validation.weight),
        "Calibrated": reliability_points(p, validation.y, validation.weight),
    }
    reliability_plot(RESULTS / "reliability.png", curves, len(validation.y))
    return {k: v for k, v in report.items() if k != "code_counts_train_real"}


def data_digest_v2(data_dir: Path) -> str:
    return hashlib.sha256((data_dir / "splits_v2" / "SPLITS.json").read_bytes()).hexdigest()
