# training/: offline model fitting

**Owner:** lead. Writes versioned artifacts and model cards to `models/`.
**Design refs:** p.13 (actor models, novelty), p.17 (goal Markov models), p.18 (name hidden in a share of sessions), p.19–20 (fusion, calibration), p.26 (splits, leave-one-framework-out).

## What it trains

- Actor model A (base features) and model B (base + extended), both LightGBM, calibrated on validation.
- The conformal novelty score (MAPIE).
- Per-goal Markov models of page transitions, fitted on legitimate training sessions only.
- The fusion model: logistic regression or EBM with monotone constraints, plus isotonic calibration on validation.
- Reliability plots.

## Rules

- Fit on train. Calibrate and tune on validation. **Never read test.**
- Hide the name-lookup result in a share of training sessions (p.18).
- Run leave-one-framework-out cross-validation inside train + validation (p.26).
- Model features come from `engine/` feature code, so training and scoring compute features the same way.
- Features that read the state store use the same time-ordered replay as evaluation (`contracts/STATE_STORE.md`). A training session must only see memory from before its own decision time.
- Fixed seeds. Every model card records data hashes, versions, hyperparameters and validation metrics.
