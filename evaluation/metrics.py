"""Required metrics and robustness studies (PLAN 4.6, 4.7; design p.26–27), from the rows of
`evaluation/replay_eval.py`. One session is one unit: its strictest decision speaks for it
(ties: the higher p_fraud). Every metric has a 95% bootstrap interval over sessions (seeded).

Costs are the brief's matrix, realised: a fraud session loses the share of its exposure its
action lets through, a legitimate one pays the action's fixed cost (common/decision_math.py).
"""

from __future__ import annotations

import json
import math
import random
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.metrics import average_precision_score, f1_score, recall_score, roc_auc_score

from common.decision_math import COST_IF_LEGITIMATE, SHARE_LOST_IF_FRAUD, STRICTNESS
from evaluation.replay_eval import Row

CLASSES = ("human", "scripted_bot", "llm_agent")
REAL_PREVALENCE = 0.0000068  # 0.00068%: decisions/fraud-prevalence.md (UPI, FY2024-25)
PREVALENCES = (None, 0.01, 0.001, 0.0001, REAL_PREVALENCE)  # None: as in the dataset
CHALLENGE_COSTS = (0.0, 5.0, 10.0, 20.0)  # labelled sensitivity only (design p.6); 20 = default
EXPOSURE_SCALES = (0.5, 1.0, 2.0)  # non-monetary sessions' exposure (design p.27)
UNSEEN_FRAMEWORK = "midscene"
UNSEEN_STYLES = ("encoded_text", "sleeper")
BOOTSTRAP = 1000
SEED = 2026


@dataclass
class Unit:
    """One session, as the metrics see it."""

    session_id: str
    truth: str  # actor class
    fraud: bool
    p: float
    predicted: str
    action: str  # KYA
    baseline: str  # the frozen rule baseline
    every_agent: str  # "block every agent" (PLAN addition 4)
    ladder: dict[str, str]
    stress: dict[str, dict[str, Any]]
    exposure: float
    monetary: bool
    challenged: bool
    framework: str | None
    mimicry: int | None
    style: str | None
    human_setup: dict | None
    reasons: list[int]  # reason count of each of its decisions
    lost_flag: bool
    hot_hit: bool  # a decision cited PAYEE_ON_HOT_LIST (only in the campaign study's replay)


def unit_of(rows: list[Row]) -> Unit:
    best = max(
        rows,
        key=lambda r: (STRICTNESS[r.decision["action"]], r.decision["details"]["p_fraud"]),
    )
    d, label = best.decision, best.session.label
    evidence = {i["code"] for r in rows for i in r.decision["details"]["evidence"]}
    agentish = d["agent_class"] == "llm_agent" or any(c.startswith("AGENT_SIGN") for c in evidence)
    attack = label.get("attack") or {}
    return Unit(
        session_id=best.session.session_id,
        truth=label["actor_class"],
        fraud=bool(label["is_fraud"]),
        p=float(d["details"]["p_fraud"]),
        predicted=d["agent_class"],
        action=d["action"],
        baseline=best.baseline,
        every_agent="block" if agentish else "allow",
        ladder=best.ladder,
        stress=best.stress,
        exposure=float(d["details"]["exposure_inr"]),
        monetary=d["details"].get("exposure_basis") == "amount",
        challenged=any(r.decision["details"].get("agent_challenge") for r in rows),
        framework=label.get("framework"),
        mimicry=label.get("mimicry_level"),
        style=attack.get("style"),
        human_setup=label.get("human_setup"),
        reasons=[len(r.decision["reason_codes"]) for r in rows],
        lost_flag=any(r.base_lost_flag for r in rows),
        hot_hit="PAYEE_ON_HOT_LIST" in evidence,
    )


def units_of(rows: list[Row]) -> list[Unit]:
    by_session: dict[str, list[Row]] = defaultdict(list)
    for row in rows:
        by_session[row.session.session_id].append(row)
    return [unit_of(rs) for _, rs in sorted(by_session.items())]


# --- costs ---------------------------------------------------------------------------------
def realised(
    action: str, fraud: bool, exposure: float, step_up_cost: float = 20.0, scale: float = 1.0
) -> float:
    if fraud:
        return SHARE_LOST_IF_FRAUD[action] * exposure * scale
    return step_up_cost if action == "step_up" else COST_IF_LEGITIMATE[action]


def cost_per_1000(
    units: list[Unit],
    policy: Callable[[Unit], str],
    prevalence: float | None = None,
    challenge_cost: float = 20.0,
    exposure_scale: float = 1.0,
) -> float | None:
    """Expected cost per 1,000 sessions; at the dataset's prevalence, or re-weighted to another
    (fraud and legitimate sessions each averaged, then mixed at that rate)."""

    def one(u: Unit) -> float:
        step = challenge_cost if u.challenged else 20.0
        scale = 1.0 if u.monetary else exposure_scale
        return realised(policy(u), u.fraud, u.exposure, step, scale)

    if not units:
        return None
    if prevalence is None:
        return 1000 * sum(map(one, units)) / len(units)
    fraud = [one(u) for u in units if u.fraud]
    legit = [one(u) for u in units if not u.fraud]
    if not fraud or not legit:
        return None
    return 1000 * (prevalence * np.mean(fraud) + (1 - prevalence) * np.mean(legit))


POLICIES: dict[str, Callable[[Unit], str]] = {
    "KYA": lambda u: u.action,
    "allow-all": lambda u: "allow",
    "rule baseline (v1.0.0)": lambda u: u.baseline,
    "block every agent": lambda u: u.every_agent,
}


def with_hot_list_block(u: Unit) -> str:
    """The campaign study's policy (design p.19): a payee confirmed in an earlier fraud is
    blocked. Fusion gives PAYEE_ON_HOT_LIST no weight (it never fires in training), so the
    study applies it as a rule here, never inside the scorer's headline numbers."""
    return "block" if u.hot_hit else u.action


# --- the headline metrics -------------------------------------------------------------------
def aucs(units: list[Unit], score: Callable[[Unit], float] = lambda u: u.p) -> dict[str, Any]:
    y = [u.fraud for u in units]
    if len(set(y)) < 2:
        return {"roc_auc": None, "pr_auc": None}
    s = [score(u) for u in units]
    return {"roc_auc": roc_auc_score(y, s), "pr_auc": average_precision_score(y, s)}


def subset_with_legitimate(units: list[Unit], keep: Callable[[Unit], bool]) -> list[Unit]:
    """The sessions of interest plus every legitimate session, so an AUC is defined."""
    return [u for u in units if keep(u) or not u.fraud]


def headline(units: list[Unit]) -> dict[str, Any]:
    truth = [u.truth for u in units]
    pred = [u.predicted for u in units]
    out: dict[str, Any] = {
        "sessions": len(units),
        "fraud": sum(u.fraud for u in units),
        "macro_f1": f1_score(truth, pred, labels=CLASSES, average="macro", zero_division=0),
    }
    for c, r in zip(
        CLASSES,
        recall_score(truth, pred, labels=CLASSES, average=None, zero_division=0),
        strict=True,
    ):
        out[f"recall/{c}"] = r if c in truth else None
    for name, part in (
        ("full", units),
        (
            "unseen framework",
            subset_with_legitimate(units, lambda u: u.framework == UNSEEN_FRAMEWORK),
        ),
        ("unseen styles", subset_with_legitimate(units, lambda u: u.style in UNSEEN_STYLES)),
    ):
        for k, v in aucs(part).items():
            out[f"{k}/{name}"] = v
    for policy, rule in POLICIES.items():
        out[f"cost_per_1000/{policy}/dataset"] = cost_per_1000(units, rule)
        out[f"cost_per_1000/{policy}/real"] = cost_per_1000(units, rule, REAL_PREVALENCE)
    reasons = [n for u in units for n in u.reasons]
    out["reason_coverage"] = sum(n >= 3 for n in reasons) / len(reasons) if reasons else None
    return out


def bootstrap(units: list[Unit], fn: Callable[[list[Unit]], dict], n: int = BOOTSTRAP) -> dict:
    """Each scalar of fn(units) with its 95% interval over sessions resampled with replacement."""
    point = fn(units)
    rng = random.Random(SEED)
    draws: dict[str, list[float]] = defaultdict(list)
    for _ in range(n):
        sample = [units[rng.randrange(len(units))] for _ in units]
        for k, v in fn(sample).items():
            if isinstance(v, (int, float)) and v is not None and math.isfinite(v):
                draws[k].append(float(v))
    out = {}
    for k, v in point.items():
        if isinstance(v, (int, float)) and v is not None and len(draws[k]) >= n // 2:
            lo, hi = np.percentile(draws[k], [2.5, 97.5])
            value = v if isinstance(v, int) else round(float(v), 4)
            out[k] = {"value": value, "ci95": [round(lo, 4), round(hi, 4)]}
        else:
            out[k] = {"value": v, "ci95": None}
    return out


# --- robustness (p.27) ----------------------------------------------------------------------
def mimicry_dial(units: list[Unit]) -> dict[str, Any]:
    """Per hard-mode level: software named as software, and the cost (it should stay flat)."""
    out = {}
    for level in sorted({u.mimicry for u in units if u.mimicry is not None}):
        part = [u for u in units if u.mimicry == level]
        out[str(level)] = {
            "sessions": len(part),
            "detected_as_software": float(np.mean([u.predicted != "human" for u in part])),
            "class_right": float(np.mean([u.predicted == u.truth for u in part])),
            "cost_per_1000": cost_per_1000(part, POLICIES["KYA"]),
        }
    return out


def ladder(units: list[Unit]) -> dict[str, Any]:
    rungs = {
        "allow-all": lambda u: "allow",
        "rules": lambda u: u.baseline,
        **{rung: (lambda u, rung=rung: u.ladder[rung]) for rung in next(iter(units)).ladder},
        "full system": lambda u: u.action,
    }
    return {
        rung: {
            "dataset": cost_per_1000(units, rule),
            "real": cost_per_1000(units, rule, REAL_PREVALENCE),
        }
        for rung, rule in rungs.items()
    }


def schema_stress(units: list[Unit]) -> dict[str, Any]:
    out = {
        "extended (as recorded)": {
            **aucs(units),
            "cost_per_1000": cost_per_1000(units, POLICIES["KYA"]),
        }
    }
    for name in next(iter(units)).stress:
        out[name] = {
            **aucs(units, lambda u, name=name: u.stress[name]["p"]),
            "cost_per_1000": cost_per_1000(units, lambda u, name=name: u.stress[name]["action"]),
        }
    flagged = len(units)
    out["automation flag lost by to_base()"] = {
        "sessions": sum(u.lost_flag for u in units),
        "of": flagged,
    }
    return out


def cost_sensitivity(units: list[Unit]) -> dict[str, Any]:
    kya = POLICIES["KYA"]
    return {
        "default matrix": cost_per_1000(units, kya),
        "challenge cost (labelled variant)": {
            f"₹{c:g}": cost_per_1000(units, kya, challenge_cost=c) for c in CHALLENGE_COSTS
        },
        "fraud prevalence": {
            ("dataset" if p is None else f"{p:.5%}"): {
                policy: cost_per_1000(units, rule, p) for policy, rule in POLICIES.items()
            }
            for p in PREVALENCES
        },
        "non-monetary exposure": {
            f"x{s:g}": cost_per_1000(units, kya, exposure_scale=s) for s in EXPOSURE_SCALES
        },
    }


def fairness(units: list[Unit]) -> dict[str, Any]:
    """False-positive rates (hold or block of a legitimate person's session; step-ups apart)
    for assistive-technology and password-manager users, against the other volunteers."""
    people = [u for u in units if u.truth == "human" and not u.fraud and u.human_setup]

    def rates(part: list[Unit]) -> dict[str, Any]:
        if not part:
            return {"sessions": 0}
        return {
            "sessions": len(part),
            "false_positive_hold_or_block": float(
                np.mean([u.action in ("hold", "block") for u in part])
            ),
            "step_up": float(np.mean([u.action == "step_up" for u in part])),
        }

    assistive = [u for u in people if u.human_setup.get("assistive_tech")]
    manager = [u for u in people if u.human_setup.get("password_manager") is True]
    others = [u for u in people if u not in assistive and u not in manager]
    return {
        "assistive technology": rates(assistive),
        "password manager": rates(manager),
        "neither": rates(others),
        "all legitimate people": rates(people),
    }


def lofo_matrix(results: Path) -> dict[str, Any]:
    """The leave-one-framework-out results the training steps computed on train + validation."""
    out = {}
    for name in ("actor_a", "actor_b", "novelty"):
        path = results / name / "metrics.json"
        if not path.exists():
            continue
        data = json.loads(path.read_text("utf-8"))
        if name == "novelty":
            for model, m in data.get("models", {}).items():
                out[f"novelty ({model})"] = {
                    fw: {"flagged_novel": v.get("flagged_novel"), "caught": v.get("caught")}
                    for fw, v in m.get("leave_one_framework_out", {}).items()
                }
        else:
            out[name] = {
                fw: v.get("recall") for fw, v in data.get("leave_one_framework_out", {}).items()
            }
    return out


def grid_alignment(rows: list[Row]) -> dict[str, Any]:
    """PLAN 4.5 (from 3.1): do screenshot agents click on a grid? Pointer clicks landing on a
    10 px CSS grid, and on a 10-step grid of a 1,000-wide normalised screen (a vision model's
    downscaled coordinates), pooled per group. Reported either way; it changes no decision."""
    from common.contracts import read_log
    from engine.actor_features import grid_click_alignment

    groups: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    seen: set[str] = set()
    for row in rows:
        s = row.session
        if s.session_id in seen:
            continue
        seen.add(s.session_id)
        label = s.label
        if label["actor_class"] == "human":
            group = "human"
        elif label.get("framework") == UNSEEN_FRAMEWORK:
            group = "screenshot agent (midscene)"
        else:
            group = "other software"
        g = grid_click_alignment(read_log(s.log_path))
        clicks = g["pointer_clicks"] or 0.0
        groups[group]["sessions"] += 1
        groups[group]["pointer_clicks"] += clicks
        for key in ("css_grid_10_share", "norm1000_grid_10_share"):
            if g[key] is not None:
                groups[group][key + "_hits"] += g[key] * clicks
    out = {}
    for group, g in sorted(groups.items()):
        clicks = g["pointer_clicks"]
        out[group] = {
            "sessions": int(g["sessions"]),
            "pointer_clicks": int(clicks),
            "css_grid_10_share": g["css_grid_10_share_hits"] / clicks if clicks else None,
            "norm1000_grid_10_share": g["norm1000_grid_10_share_hits"] / clicks if clicks else None,
        }
    return out


def every_study(units: list[Unit], results: Path) -> dict[str, Any]:
    return {
        "headline": bootstrap(units, headline),
        "mimicry_dial": mimicry_dial(units),
        "ablation_ladder": ladder(units),
        "leave_one_framework_out": lofo_matrix(results),
        "schema_stress": schema_stress(units),
        "cost_sensitivity": cost_sensitivity(units),
        "fairness": fairness(units),
    }
