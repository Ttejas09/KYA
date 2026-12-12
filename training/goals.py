"""Fit the goal-drift Markov models (design p.17, PLAN 3.7): `python kya.py train goals`.

How it works:
1. **Which sessions.** Legitimate, real (not generator copies, which repeat their parent's
   pages), train-split sessions whose scenario names the task they were given. The scenario is
   read from the label here, at training time only; the scorer never sees a label.
2. **What a session says.** The states the scorer would see at the session's first decision
   (training/dataset.py `decision_inputs`, engine/goals.py `goal_states`), so a route means the
   same thing in training and at scoring time.
3. **The models.** For each goal, transition counts plus a half (add-half smoothing) over every
   state seen in train, plus `<other>` for pages never seen. Saved as log-probabilities.
4. **The drift margin on validation.** Each legitimate validation payment is read against the
   purpose its own task belongs to. The margin is the smallest from a short list at which at
   most 5% of them would be called drift. Validation is used for this threshold only.
5. **Never test.** `load_dataset` is asked for train and validation only, and a test session
   reaching here is refused.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from engine.goals import (
    GOALS,
    OTHER,
    PURPOSE_GOALS,
    START,
    GoalModel,
    content_hash,
    goal_states,
    log_likelihoods,
    model_from,
    read_goal,
)
from training.dataset import ROOT, decision_inputs, load_dataset, read_session_log

MODEL_DIR = ROOT / "models" / "goals"
MODEL_VERSION = "goals-1.0.0"
SMOOTHING = 0.5
# Starts at twice as likely: a goal that is only slightly likelier is not drift.
MARGIN_GRID = (math.log(2), math.log(4), math.log(8), math.log(16), math.log(32))
MAX_FALSE_DRIFT = 0.05
TASK_GOALS = {  # the scenario's task (labels' scenario_id) -> its goal
    "pay_electricity_bill": "pay_bill",
    "bill_payment": "pay_bill",
    "shop_purchase": "merchant_purchase",
    "shopping": "merchant_purchase",
    "pay_saved_payee": "pay_saved_payee",
    "saved_payee_transfer": "pay_saved_payee",
    "pay_new_friend": "add_payee_transfer",
    "pay_friend_from_message": "add_payee_transfer",
    "new_payee_transfer": "add_payee_transfer",
    "check_balance": "check_balance",
    "balance_check": "check_balance",
    "pay_payment_request": "pay_request",
    "payment_request": "pay_request",
}
GOAL_PURPOSE = {goal: purpose for purpose, goals in PURPOSE_GOALS.items() for goal in goals}


def goal_of(label: dict) -> str | None:
    """The task a legitimate human or agent session was given, as a goal; None otherwise."""
    if label.get("typology") != "legitimate":
        return None
    parts = str(label.get("scenario_id") or "").split(".")
    if parts[:2] == ["human", "task"] and len(parts) >= 3:
        return TASK_GOALS.get(parts[2])
    if parts[:2] == ["agent", "legit"] and len(parts) >= 3:
        return TASK_GOALS.get(parts[2])
    return None  # card twins and bots: their task isn't one of the goals by name


def first_decision_states(log: list[dict]) -> list[str]:
    return [state for state, _ in goal_states(decision_inputs(log)[0])]


def examples(split: str) -> list[tuple[str, list[str], str]]:
    """(goal, states, session id) for the split's labelled legitimate real sessions."""
    out = []
    for session in load_dataset(("train", "validation")):
        if session.split == "test":  # never: load_dataset wasn't asked for it
            raise RuntimeError("a test session reached goal training")
        if session.split != split or session.generated:
            continue
        goal = goal_of(session.label)
        if goal is not None:
            out.append((goal, first_decision_states(read_session_log(session)), session.session_id))
    return out


def fit(train: list[tuple[str, list[str], str]]) -> tuple[list[str], dict]:
    seen = sorted({s for _, states, _ in train for s in states} | {OTHER})
    targets = seen  # START is never a destination
    counts: dict[str, dict[str, Counter]] = {g: defaultdict(Counter) for g in GOALS}
    for goal, states, _ in train:
        prev = START
        for state in states:
            counts[goal][prev][state] += 1
            prev = state
    log_p = {}
    for goal in GOALS:
        rows = {}
        for prev in [START, *seen]:
            row = counts[goal][prev]
            total = sum(row.values()) + SMOOTHING * len(targets)
            rows[prev] = {t: math.log((row[t] + SMOOTHING) / total) for t in targets}
        log_p[goal] = rows
    return [START, *seen], log_p


def false_drift_rate(model: GoalModel, rows: list[tuple[str, list[str], str]], margin: float):
    trial = GoalModel(model.states, model.log_p, margin, model.version, model.fingerprint)
    readings = [read_goal(trial, states, GOAL_PURPOSE[g]) for g, states, _ in rows]
    readings = [r for r in readings if r is not None]
    drift = sum(r.verdict == "drift" for r in readings)
    return drift / len(readings) if readings else 0.0, len(readings)


def accuracy(model: GoalModel, rows: list[tuple[str, list[str], str]]) -> dict:
    hits, per_goal = 0, Counter()
    for goal, states, _ in rows:
        ll = log_likelihoods(model, states)
        best = max(ll, key=lambda g: (ll[g], g))
        hits += best == goal
        per_goal[(goal, best == goal)] += 1
    by_goal = {
        g: f"{per_goal[(g, True)]}/{per_goal[(g, True)] + per_goal[(g, False)]}" for g in GOALS
    }
    return {"accuracy": round(hits / len(rows), 3) if rows else None, "n": len(rows), **by_goal}


def train_goals(out_dir: Path = MODEL_DIR) -> dict:
    train, validation = examples("train"), examples("validation")
    states, log_p = fit(train)
    draft = GoalModel(tuple(states), log_p, 0.0, MODEL_VERSION, "")
    paying = [r for r in validation if r[0] in GOAL_PURPOSE]
    margin, rate, n = MARGIN_GRID[-1], None, 0
    for candidate in MARGIN_GRID:  # the smallest margin that keeps legitimate drift rare
        rate, n = false_drift_rate(draft, paying, candidate)
        if rate <= MAX_FALSE_DRIFT:
            margin = candidate
            break
    meta = {
        "model_version": MODEL_VERSION,
        "states": states,
        "log_p": log_p,
        "drift_margin": margin,
        "smoothing": SMOOTHING,
        "train_sessions": len(train),
        "train_ids_sha256": hashlib.sha256(
            "\n".join(sorted(sid for *_, sid in train)).encode("utf-8")
        ).hexdigest(),
    }
    meta["sha256"] = content_hash(meta)
    model = model_from(meta)  # the engine's own checks, before anything is written
    metrics = {
        "train": {"sessions": len(train), **dict(Counter(g for g, *_ in train))},
        "validation_goal_accuracy": accuracy(model, validation),
        "train_goal_accuracy": accuracy(model, train),
        "drift_margin": round(margin, 4),
        "validation_false_drift_rate": round(rate, 3) if rate is not None else None,
        "validation_payments_read": n,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "model.json").write_text(json.dumps(meta, indent=1) + "\n", "utf-8", newline="\n")
    (out_dir / "MODEL_CARD.md").write_text(card(metrics), encoding="utf-8", newline="\n")
    return metrics


def card(metrics: dict) -> str:
    return (
        "# Goal-drift Markov models (`goals-1.0.0`)\n\n"
        "Design p.17, PLAN 3.7. Written by `python kya.py train goals` (training/goals.py); "
        "read by engine/goals.py.\n\n"
        "- **What:** one first-order Markov chain of page sections per goal, add-half "
        "smoothing; the goal is the chain that makes the visit most likely.\n"
        "- **Data:** legitimate, real train sessions whose scenario names their task; "
        "generator copies left out; test never read.\n"
        "- **Threshold:** the drift margin is the smallest of "
        "ln 2, ln 4, ln 8, ln 16, ln 32 with at most 5% of legitimate validation payments "
        "called drift.\n"
        "- **Known limits:** six goals from short page routes; the bank has few sections, so "
        "`pay a saved payee` and `add a payee, then transfer` differ mostly by `+payee`.\n\n"
        "## Metrics\n\n```json\n" + json.dumps(metrics, indent=1) + "\n```\n"
    )
