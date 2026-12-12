"""Actor model B (design p.13, PLAN 3.2): base + extended features, `python kya.py train actor-b`.

Exactly model A's recipe (training/actor_model.py: the same splits, class balance, grouped CV,
settings grid and selection rule, temperature on validation within [1, 8], the same
leave-one-framework-out report), with two differences:
- **Features:** the 31 base features plus the 11 extended ones (pointer paths, teleport clicks,
  Fitts's-law aiming, how each field was filled, clicks on things never scrolled into view).
  Behaviour only: engine/actor_features.py strips identity before any feature (invariant 7).
- **Decisions:** only those whose log carries extended telemetry, because the engine gives B
  only those (engine/actor_model.py `pick_model`); a plain-HTTP bot or a base-only log goes to
  model A. So httpx has no B decisions, and B's leave-one-framework-out has four folds.

Never reads test (training/dataset.py refuses it unless named). Writes models/actor_b/ and
results/actor_b/metrics.json.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from engine.actor_features import ALL_FEATURES
from training.actor_model import ROOT, ActorSpec, train_actor
from training.dataset import DATA

SPEC_B = ActorSpec(
    name="B",
    version="actor_b-1.0.0",
    features=ALL_FEATURES,
    command="actor-b",
    model_dir=ROOT / "models" / "actor_b",
    results=ROOT / "results" / "actor_b",
    extended_only=True,
)


def train_actor_b(data_dir: Path = DATA) -> dict[str, Any]:
    return train_actor(SPEC_B, data_dir)
