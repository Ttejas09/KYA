# models/

Versioned trained artifacts, written only by `training/` and loaded once at start-up by `engine/`.

Each artifact has a model card that records the training data hash, the split, the code version, hyperparameters, the calibration method and the validation metrics. The version appears in every decision's `details.versions`.
