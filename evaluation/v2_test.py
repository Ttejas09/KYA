"""v2's single test read (decisions/batch-b2.md §6): `python kya.py eval v2-test`.

fusion-1.0.0 (models/fusion, the frozen v1 model) and fusion-2.0.0 (models/fusion_v2) are each
judged on dataset v2's test split, which holds B2's test window only: blind cards B1 put in its
test window, run once each, attack and twin alike.

How it works:
1. **Once, after the freeze.** It refuses to run unless data/splits_v2 is frozen, and refuses a
   second run once results/fusion_v2/test.json exists; `train fusion --dataset v2` refuses too
   from then on. The file records both models' fingerprints and v2's split hash; commit it and
   tag the commit, so a second read would show in git. Nothing it computes feeds any model.
2. **One replay per model.** v2's train, validation and test go through one store in time order,
   seeded as training seeds it (B2's edits after B1's). A model's actions feed back into the
   store (a blocked payment is never counted on its mandate), so each model gets its own replay,
   exactly as if it had been the live one. The actor models, novelty and every rule are the same
   in both; only fusion differs.
3. **The verdict, fixed before the read:** fusion-2.0.0 replaces models/fusion only if, on v2
   test, its ROC-AUC is at least fusion-1.0.0's and its realised cost per 1,000 sessions (the
   dataset's prevalence) is no higher. Both are reported either way, with 95% bootstrap intervals,
   beside v1's frozen result, never in its place.
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from common.state_store import FutureWriteError, rebuild
from engine.fusion import MODEL_PATH, FusionModel, load_fusion_model
from engine.score import decide, ledger_of
from evaluation.baselines.rule_based import decide_rule_baseline
from evaluation.metrics import bootstrap, headline, units_of
from evaluation.replay_eval import Row
from jobs.mandate_counters import decided_writes
from jobs.memory_update import MemoryUpdater, account_owners
from training.dataset import DATA, ROOT, load_dataset
from training.replay import OBSERVE, counted_in, observe_writes, seed_writes, timeline

V2_MODEL = ROOT / "models" / "fusion_v2" / "model.json"
OUT = ROOT / "results" / "fusion_v2" / "test.json"


def v2_frozen(data_dir: Path) -> bool:
    path = data_dir / "splits_v2" / "SPLITS.json"
    return path.is_file() and bool(json.loads(path.read_text("utf-8")).get("frozen"))


def rows_with(model: FusionModel, data_dir: Path, progress: bool) -> list[Row]:
    """Every v2 test decision with this fusion model live (module docstring, step 2)."""
    sessions = load_dataset(("train", "validation", "test"), data_dir, version="2")
    store = rebuild(seed_writes(data_dir=data_dir, later=(data_dir / "b2",)), None)
    memory = MemoryUpdater(account_owners(ROOT / "data" / "state", data_dir))
    decided: dict[str, list] = defaultdict(list)
    rows: list[Row] = []
    steps = timeline(sessions)
    for n, (at_ms, step, _, index, session, events) in enumerate(steps):
        if progress and n % 250 == 0:
            print(f"  v2 test replay {n}/{len(steps)}", file=sys.stderr)
        if step == OBSERVE:
            store.apply(observe_writes(store, events, memory, decided.pop(session.session_id, [])))
            continue
        try:
            view = store.view(at_ms)
        except FutureWriteError:
            continue
        lanes = ledger_of(events, view, replay_overruns=[])
        try:
            decision = decide(lanes, events, fusion_model=model)
        except ValueError:  # fewer than 3 reasons: live, a 503 and the bank's step-up
            decision = None
        action = decision["action"] if decision is not None else "step_up"
        if not session.generated:
            if decision is not None:
                decided[session.session_id].append(
                    [i["code"] for i in decision["details"]["evidence"]]
                )
            store.apply(decided_writes(events, action, at_ms, counted_in(store)))
        if session.split == "test" and not session.generated and decision is not None:
            rows.append(Row(session, index, decision, decide_rule_baseline(events).action))
    return rows


def evaluate_v2_test(data_dir: Path = DATA, progress: bool = True) -> dict[str, Any]:
    if not v2_frozen(data_dir):
        raise RuntimeError("v2's test is read once, after `kya.py dataset build --v2 --freeze`")
    if OUT.exists():
        raise RuntimeError(f"{OUT.relative_to(ROOT)} exists: v2's test has been read already")
    models = {
        "fusion-1.0.0": load_fusion_model(MODEL_PATH),
        "fusion-2.0.0": load_fusion_model(V2_MODEL),
    }
    results = {}
    for name, model in models.items():
        units = units_of(rows_with(model, data_dir, progress))
        results[name] = bootstrap(units, headline)  # each value with its 95% interval
    old, new = results["fusion-1.0.0"], results["fusion-2.0.0"]
    auc, cost = "roc_auc/full", "cost_per_1000/KYA/dataset"
    verdict = {
        "auc new >= old": new[auc]["value"] >= old[auc]["value"],
        "cost new <= old": new[cost]["value"] <= old[cost]["value"],
    }
    report = {
        "models": results,
        "verdict": verdict,
        "replace_v1_model": all(verdict.values()),
        # What was read: each model's fingerprint and the split, so the read can be audited.
        "read": {
            "fingerprints": {name: m.fingerprint for name, m in models.items()},
            "splits_v2_sha256": hashlib.sha256(
                (data_dir / "splits_v2" / "SPLITS.json").read_bytes()
            ).hexdigest(),
        },
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=1, default=float) + "\n", "utf-8", newline="\n")
    return report
