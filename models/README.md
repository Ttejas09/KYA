# models/

Versioned trained artifacts, written only by `training/` and loaded once at start-up by `engine/`.

Each artifact has a model card that records the training data hash, the split, the code version, hyperparameters, the calibration method and the validation metrics. The version appears in every decision's `details.versions`.

| Folder | What | Written by |
|---|---|---|
| `actor_a/` | actor model A (LightGBM on the base features), PLAN 2.8 | `python kya.py train actor-a` |
| `fusion/` | fusion v1: the evidence ledger to p_fraud (bounded logistic regression, isotonic on validation), PLAN 2.12 | `python kya.py train fusion` |
