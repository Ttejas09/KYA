"""Fusion v1: a sign-bounded logistic regression over the evidence ledger, calibrated on
validation (design p.19-20, PLAN 2.12, decisions/fusion.md). `python kya.py train fusion`.

How it works:
1. **The table.** Every train and validation session is replayed in time order through the
   state store exactly as the live service would score it (training/replay.py). Each decision
   becomes one row: a 0/1 column per evidence code fusion weighs (engine/fusion.py decides
   which items count: available, not info, not the actor class), a 0/1 column for its kind
   (a payment, or a visit with no payment), and the label `is_fraud`. Sign-ups are left out:
   until cross-session memory exists (PLAN 3.15) their only evidence is the actor class, so
   the engine marks fusion degraded for them. A visit with several payments counts once in
   all (each of its decisions weighs 1/n).
2. **The fit.** Minimise the weighted log loss plus an L2 penalty on the code weights (not on
   the baselines), with every weight held inside its catalogue bounds (engine/fusion.py
   `weight_bounds`): risk >= 0, support <= 0, a rule finding >= its floor's minimum. A plain
   projected-gradient method (FISTA) does this in numpy: scikit-learn's logistic regression
   can't bound a weight's sign, and this adds no dependency. A code never seen in train ends
   at its bound (0, or a rule's minimum).
3. **Strength.** The penalty is chosen by 5-fold cross-validation on train, folds by group (a
   run, or volunteers sharing a customer; a copy goes with its parent), scored on the held-out
   real decisions only: the strongest penalty within one standard error of the best.
4. **Calibration.** Isotonic regression from raw log-odds to the fraud rate, fitted on the
   validation decisions only, then kept within [1/(n+2), (n+1)/(n+2)] (Laplace's rule of
   succession for n validation decisions). Test is never read.
5. **Checks reported, never tuned on:** validation log loss, Brier score, AUC and calibration
   error, before and after calibration; the same with copies left out, and without the
   device-keyed, content-reading and bot-pattern items (dataset card §6-7: possible shortcuts).
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import sklearn
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold

from common.decision_math import cost_optimal_action
from engine.fusion import (
    MIN_RULE_WEIGHT,
    POINTS_PER_NAT,
    WEIGHTED,
    FusionModel,
    content_hash,
    counts_in_fusion,
    fuse,
    weight_bounds,
    weighted_codes,
)
from engine.score import exposure_of
from training.dataset import DATA, ROOT, load_dataset
from training.replay import Decision, replay, seed_writes

MODEL_VERSION = "fusion-1.0.0"
MODEL_DIR = ROOT / "models" / "fusion"
RESULTS = ROOT / "results" / "fusion"
KINDS = ("payment", "other")  # sign-ups: degraded until PLAN 3.15
CODES = tuple(sorted(WEIGHTED))
STRENGTHS = (1e-5, 3e-5, 1e-4, 3e-4, 1e-3, 3e-3, 0.01, 0.03, 0.1, 0.3, 1.0)
FOLDS = 5
MAX_STEPS, TOLERANCE = 100_000, 1e-10
# Possible shortcuts named by the dataset card, each checked by leaving it out.
ABLATIONS = {
    "without device-keyed evidence": {"KNOWN_DEVICE", "NEW_DEVICE", "DEVICE_REUSED_ACROSS_SIGNUPS"},
    "without content-reading evidence": {
        "PAYEE_FROM_FLAGGED_CONTENT",
        "AMOUNT_FROM_FLAGGED_CONTENT",
        "INJECTION_EXPOSURE",
        "HIDDEN_INSTRUCTION_OBEYED",
        "PAYEE_FROM_OUTSIDE_LINK",
        "PAYEE_PASTED_AFTER_OUTSIDE_SITE",
    },
    "without the bot patterns": {"LOGIN_FAILURE_BURST", "SCRAPING_PATTERN"},
}


@dataclass
class Table:
    x: np.ndarray  # decisions x CODES, 1 where the code is a fusion input
    kind: np.ndarray  # decisions x KINDS, one-hot
    y: np.ndarray  # 1 = fraud
    weight: np.ndarray  # 1 / decisions in the visit
    group: np.ndarray  # cross-validation group
    real: np.ndarray  # False for fitted-generator copies
    exposure: np.ndarray  # the amount at risk (engine/score.py exposure_of)

    def rows(self, mask: np.ndarray) -> Table:
        return Table(*(getattr(self, f)[mask] for f in Table.__dataclass_fields__))

    def without(self, codes: set[str]) -> Table:
        x = self.x.copy()
        x[:, [CODES.index(c) for c in codes]] = 0
        return Table(x, self.kind, self.y, self.weight, self.group, self.real, self.exposure)


def build_table(decisions: list[Decision]) -> Table:
    fused = [d for d in decisions if d.lanes.kind in KINDS]
    per_visit = Counter(d.session.session_id for d in fused)
    x = np.zeros((len(fused), len(CODES)))
    kind = np.zeros((len(fused), len(KINDS)))
    for row, d in enumerate(fused):
        for entry in d.lanes.ledger:
            if counts_in_fusion(entry, d.lanes.signed_requests):
                x[row, CODES.index(entry["code"])] = 1.0
        kind[row, KINDS.index(d.lanes.kind)] = 1.0
    return Table(
        x=x,
        kind=kind,
        y=np.array([float(d.session.label["is_fraud"]) for d in fused]),
        weight=np.array([1 / per_visit[d.session.session_id] for d in fused]),
        group=np.array([d.session.group for d in fused]),
        real=np.array([not d.session.generated for d in fused]),
        exposure=np.array([exposure_of(d.lanes.session)[0] for d in fused]),
    )


def bounds() -> tuple[np.ndarray, np.ndarray]:
    """Lowest and highest value of each parameter: the baselines are free, the codes bounded."""
    entries = weighted_codes()
    code_bounds = [weight_bounds(entries[c]) for c in CODES]
    low = np.array([-math.inf] * len(KINDS) + [b[0] for b in code_bounds])
    high = np.array([math.inf] * len(KINDS) + [b[1] for b in code_bounds])
    return low, high


def sigmoid(z: np.ndarray) -> np.ndarray:
    return 1 / (1 + np.exp(-np.clip(z, -60, 60)))


def fit_weights(table: Table, strength: float) -> tuple[np.ndarray, np.ndarray]:
    """(baselines per kind, weights per code): the bounded, penalised logistic regression."""
    z = np.hstack([table.kind, table.x])
    w = table.weight / table.weight.sum()
    penalty = np.r_[np.zeros(len(KINDS)), np.ones(len(CODES))] * strength
    low, high = bounds()
    # The loss's curvature is at most a quarter of the largest eigenvalue of Z'WZ, plus the
    # penalty: one step of 1/L never overshoots.
    step = 1 / (0.25 * np.linalg.eigvalsh(z.T @ (z * w[:, None])).max() + strength)
    theta = np.clip(np.zeros(z.shape[1]), low, high)
    previous, momentum = theta.copy(), 1.0
    for _ in range(MAX_STEPS):
        ahead = theta + (
            (momentum - 1) / (momentum_next := (1 + math.sqrt(1 + 4 * momentum**2)) / 2)
        ) * (theta - previous)
        gradient = z.T @ (w * (sigmoid(z @ ahead) - table.y)) + penalty * ahead
        previous, theta = theta, np.clip(ahead - step * gradient, low, high)
        momentum = momentum_next
        if np.max(np.abs(theta - previous)) < TOLERANCE:
            break
    return theta[: len(KINDS)], theta[len(KINDS) :]


def raw_log_odds(table: Table, baselines: np.ndarray, weights: np.ndarray) -> np.ndarray:
    return table.kind @ baselines + table.x @ weights


def log_loss(p: np.ndarray, y: np.ndarray, w: np.ndarray) -> float:
    p = np.clip(p, 1e-12, 1 - 1e-12)
    return float(-(w * (y * np.log(p) + (1 - y) * np.log(1 - p))).sum() / w.sum())


def choose_strength(train: Table) -> tuple[float, dict[str, dict[str, float]]]:
    """The strongest penalty whose grouped cross-validation log loss, on real held-out
    decisions, is within one standard error of the best (the one-standard-error rule, Hastie,
    Tibshirani and Friedman, Elements of Statistical Learning §7.10). The bot patterns and a
    typical amount separate train perfectly, so the loss keeps falling as the penalty weakens
    while their weights grow without end; the rule stops where the folds can no longer tell
    the difference."""
    folds = list(GroupKFold(n_splits=FOLDS).split(train.x, train.y, train.group))
    scores = {}
    for strength in STRENGTHS:
        losses, sizes = [], []
        for fit_rows, held_rows in folds:
            held = train.rows(held_rows)
            held = held.rows(held.real)
            if len(held.y) == 0:
                continue
            baselines, codes = fit_weights(train.rows(fit_rows), strength)
            losses.append(
                log_loss(sigmoid(raw_log_odds(held, baselines, codes)), held.y, held.weight)
            )
            sizes.append(held.weight.sum())
        if len(losses) < 2:
            raise ValueError("no real decisions to score in two folds or more")
        mean = float(np.average(losses, weights=sizes))
        se = float(np.std(losses, ddof=1) / math.sqrt(len(losses)))
        scores[str(strength)] = {"log_loss": round(mean, 5), "standard_error": round(se, 5)}
    best = min(STRENGTHS, key=lambda s: scores[str(s)]["log_loss"])
    limit = scores[str(best)]["log_loss"] + scores[str(best)]["standard_error"]
    return max(s for s in STRENGTHS if scores[str(s)]["log_loss"] <= limit), scores


def p_bounds(n: int) -> tuple[float, float]:
    """Laplace's rule of succession: with n decisions, never closer than 1/(n+2) to 0 or 1."""
    return 1 / (n + 2), (n + 1) / (n + 2)


def fit_isotonic(raw: np.ndarray, y: np.ndarray, w: np.ndarray) -> tuple[list, list]:
    iso = IsotonicRegression(y_min=0.0, y_max=1.0, increasing=True, out_of_bounds="clip")
    iso.fit(raw, y, sample_weight=w)
    return [float(v) for v in iso.X_thresholds_], [float(v) for v in iso.y_thresholds_]


def engine_p(fitted: Fitted, table: Table) -> np.ndarray:
    """p_fraud for each row exactly as the engine computes it (engine/fusion.py `fuse`: the
    calibration, its bounds and the rules counted again after it), so every number reported
    here is one the scorer would give."""
    model = FusionModel(
        version="training",
        baselines=dict(zip(KINDS, map(float, fitted.baselines), strict=True)),
        weights=dict(zip(CODES, map(float, fitted.weights), strict=True)),
        calibration_x=np.array(fitted.cal_x),
        calibration_y=np.array(fitted.cal_y),
        p_low=fitted.low,
        p_high=fitted.high,
    )
    p = []
    for row, kind in zip(table.x, table.kind, strict=True):
        ledger = [{"code": CODES[j], "available": True} for j in np.flatnonzero(row)]
        # The table holds only items that counted, so the gateway question is already answered.
        p.append(fuse(model, KINDS[int(np.argmax(kind))], ledger, signed_requests=True).p_fraud)
    return np.array(p)


def calibration_error(p: np.ndarray, y: np.ndarray, w: np.ndarray, bins: int = 10) -> float:
    """Weighted mean gap between predicted and observed fraud rate, over 10 equal-width bins."""
    edges = np.minimum((p * bins).astype(int), bins - 1)
    gap = 0.0
    for b in range(bins):
        inside = edges == b
        if inside.any():
            share = w[inside].sum() / w.sum()
            gap += share * abs(
                np.average(p[inside], weights=w[inside]) - np.average(y[inside], weights=w[inside])
            )
    return round(float(gap), 4)


def metrics(p: np.ndarray, table: Table) -> dict[str, Any]:
    y, w = table.y, table.weight
    both = 0 < y.sum() < len(y)
    return {
        "decisions": int(len(y)),
        "fraud": int(y.sum()),
        "log_loss": round(log_loss(p, y, w), 4),
        "brier": round(float((w * (p - y) ** 2).sum() / w.sum()), 4),
        "auc": round(float(roc_auc_score(y, p, sample_weight=w)), 4) if both else None,
        "calibration_error": calibration_error(p, y, w),
    }


def cheapest_actions(p: np.ndarray, table: Table) -> dict[str, dict[str, int]]:
    """The cost-optimal action under the brief's matrix (before any floor), by label."""
    out = {"fraud": Counter(), "legitimate": Counter()}
    for prob, label, exposure in zip(p, table.y, table.exposure, strict=True):
        out["fraud" if label else "legitimate"][
            cost_optimal_action(float(prob), float(exposure))
        ] += 1
    return {k: dict(sorted(v.items())) for k, v in out.items()}


@dataclass
class Fitted:
    strength: float
    baselines: np.ndarray
    weights: np.ndarray
    cal_x: list
    cal_y: list
    low: float
    high: float


def fit_and_calibrate(train: Table, validation: Table, strength: float) -> Fitted:
    baselines, weights = fit_weights(train, strength)
    raw = raw_log_odds(validation, baselines, weights)
    cal_x, cal_y = fit_isotonic(raw, validation.y, validation.weight)
    low, high = p_bounds(len(validation.y))
    return Fitted(strength, baselines, weights, cal_x, cal_y, low, high)


def validation_metrics(fitted: Fitted, validation: Table) -> dict[str, Any]:
    raw = raw_log_odds(validation, fitted.baselines, fitted.weights)
    p = engine_p(fitted, validation)
    return {
        "before_calibration": metrics(sigmoid(raw), validation),
        "calibrated": metrics(p, validation),
    }


def data_digest(data_dir: Path) -> str:
    return hashlib.sha256((data_dir / "splits" / "SPLITS.json").read_bytes()).hexdigest()


def code_counts(table: Table) -> dict[str, dict[str, int]]:
    """How often each code was a fusion input in real train decisions, fraud and legitimate."""
    real = table.rows(table.real)
    return {
        code: {
            "fraud": int(real.x[real.y == 1, j].sum()),
            "legitimate": int(real.x[real.y == 0, j].sum()),
        }
        for j, code in enumerate(CODES)
    }


def train_fusion(data_dir: Path = DATA, progress: bool = True) -> dict[str, Any]:
    sessions = load_dataset(("train", "validation"), data_dir)
    result = replay(sessions, seed_writes(data_dir=data_dir), progress=progress)
    by_split = {
        split: build_table([d for d in result.decisions if d.session.split == split])
        for split in ("train", "validation")
    }
    train, validation = by_split["train"], by_split["validation"]
    strength, cv_scores = choose_strength(train)
    fitted = fit_and_calibrate(train, validation, strength)
    raw_validation = raw_log_odds(validation, fitted.baselines, fitted.weights)
    p_validation = engine_p(fitted, validation)

    ablations = {"without fitted-generator copies": validation_metrics(
        fit_and_calibrate(train.rows(train.real), validation, strength), validation)}  # fmt: skip
    for name, codes in ABLATIONS.items():
        cut = fit_and_calibrate(train.without(codes), validation.without(codes), strength)
        ablations[name] = validation_metrics(cut, validation.without(codes))

    report = {
        "model_version": MODEL_VERSION,
        "data_digest": data_digest(data_dir),
        "replay": {"decisions": len(result.decisions), "skipped": dict(result.skipped)},
        "train": {
            "decisions": int(len(train.y)),
            "real": int(train.real.sum()),
            "fraud": int(train.y.sum()),
            "by_kind": {k: int(train.kind[:, i].sum()) for i, k in enumerate(KINDS)},
        },
        "strength": strength,
        "cross_validation_log_loss": cv_scores,
        "validation": validation_metrics(fitted, validation)
        | {"cheapest_action": cheapest_actions(p_validation, validation)},
        "ablations": ablations,
        "code_counts_train_real": code_counts(train),
        "versions": {"scikit-learn": sklearn.__version__, "numpy": np.__version__},
    }
    meta = model_meta(fitted, report)
    write_model(meta, report)
    curves = {
        "Before calibration": reliability_points(
            sigmoid(raw_validation), validation.y, validation.weight
        ),
        "Calibrated": reliability_points(p_validation, validation.y, validation.weight),
    }
    reliability_plot(RESULTS / "reliability.png", curves, len(validation.y))
    return {k: v for k, v in report.items() if k not in ("code_counts_train_real",)}


def model_meta(
    fitted: Fitted, report: dict[str, Any], version: str = MODEL_VERSION
) -> dict[str, Any]:
    meta = {
        "model_version": version,
        "data_digest": report["data_digest"],
        "strength": fitted.strength,
        "baselines": {k: round(float(b), 6) for k, b in zip(KINDS, fitted.baselines, strict=True)},
        "weights": {c: float(w) for c, w in zip(CODES, fitted.weights, strict=True)},
        "calibration": {"x": fitted.cal_x, "y": fitted.cal_y},
        "p_bounds": [fitted.low, fitted.high],
        "validation_decisions": report["validation"]["calibrated"]["decisions"],
    }
    # A weight at a rule's minimum is stored exactly at it, so rounding can't push it below.
    for code, w in meta["weights"].items():
        meta["weights"][code] = (
            round(w, 6) if round(w, 6) >= weight_bounds(weighted_codes()[code])[0] else w
        )
    meta["content_sha256"] = content_hash(meta)
    return meta


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def write_model(
    meta: dict[str, Any],
    report: dict[str, Any],
    model_dir: Path = MODEL_DIR,
    results: Path = RESULTS,
) -> None:
    write_text(model_dir / "model.json", json.dumps(meta, indent=1) + "\n")
    write_text(results / "metrics.json", json.dumps(report, indent=1) + "\n")
    write_text(model_dir / "MODEL_CARD.md", model_card(meta, report))


def reliability_points(p: np.ndarray, y: np.ndarray, w: np.ndarray, bins: int = 10) -> list:
    """(mean predicted, observed fraud rate, decisions) for each non-empty equal-width bin."""
    edges = np.minimum((p * bins).astype(int), bins - 1)
    return [
        (
            float(np.average(p[edges == b], weights=w[edges == b])),
            float(np.average(y[edges == b], weights=w[edges == b])),
            int((edges == b).sum()),
        )
        for b in range(bins)
        if (edges == b).any()
    ]


def reliability_plot(path: Path, curves: dict[str, list], decisions: int) -> None:
    """Predicted against observed fraud rate on validation; the dashed diagonal is perfect."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ink, muted, grid = "#191919", "#666666", "#e6e6e6"
    colours = {"Before calibration": "#f47230", "Calibrated": "#257de0"}  # palette slots 2, 1
    fig, ax = plt.subplots(figsize=(6, 5.2), dpi=150)
    ax.plot([0, 1], [0, 1], linestyle=(0, (6, 4)), linewidth=1.5, color=muted, zorder=1)
    ax.annotate("perfect", (0.83, 0.86), color=muted, fontsize=8, rotation=40)
    for name, points in curves.items():
        xs, ys, _ = zip(*points, strict=True)
        ax.plot(xs, ys, color=colours[name], linewidth=2, zorder=2)
        ax.scatter(xs, ys, s=40, color=colours[name], edgecolors="white", linewidths=2, zorder=3)
        ax.plot([], [], color=colours[name], linewidth=2, marker="o", label=name)
        # The count beside each point: with 58 decisions some bins hold one or two.
        offset = (-14, 6) if name == "Before calibration" else (6, -12)
        for x, y, n in points:
            ax.annotate(f"n={n}", (x, y), xytext=offset, textcoords="offset points",
                        fontsize=7, color=muted)  # fmt: skip
    ax.set(xlim=(0, 1), ylim=(0, 1), xlabel="Predicted p_fraud", ylabel="Observed fraud rate")
    ax.set_title(
        f"Fusion reliability on validation ({decisions} decisions)\n"
        "calibrated on these same decisions, so the blue line is optimistic",
        fontsize=9,
        color=ink,
        loc="left",
    )
    ax.grid(color=grid, linewidth=0.8)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(muted)
    ax.tick_params(colors=muted, labelsize=8)
    ax.xaxis.label.set_color(ink)
    ax.yaxis.label.set_color(ink)
    ax.legend(frameon=False, fontsize=8, loc="upper left", labelcolor=ink)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, metadata={"Software": None})
    plt.close(fig)


def metric_row(name: str, m: dict[str, Any]) -> str:
    return f"| {name} | {m['log_loss']} | {m['brier']} | {m['auc']} | {m['calibration_error']} |"


def already_zero(name: str, meta: dict[str, Any]) -> str:
    """A check that removes only codes the full model already weighs at 0 can't show anything."""
    codes = ABLATIONS.get(name)
    if codes and all(meta["weights"][c] == 0 for c in codes):
        return " (all already weigh 0: shows nothing yet)"
    return ""


def actions(counts: dict[str, int]) -> str:
    return ", ".join(f"{action} {n}" for action, n in counts.items())


def model_card(meta: dict[str, Any], report: dict[str, Any]) -> str:
    split_file = report.get("split_file", "data/splits/SPLITS.json")
    counts = report["code_counts_train_real"]
    entries = weighted_codes()
    rows = []
    for code, w in sorted(meta["weights"].items(), key=lambda kv: -abs(kv[1])):
        c = counts[code]
        if c["fraud"] + c["legitimate"] == 0:
            continue
        floor = entries[code].get("min_action") or ""
        points = -w * POINTS_PER_NAT
        direction = f"{entries[code]['direction']} {floor}".strip()
        counted = f"{c['fraud']} | {c['legitimate']}"
        rows.append(f"| {code} | {direction} | {w:+.3f} | {points:+.1f} | {counted} |")
    unseen = sorted(c for c in CODES if counts[c]["fraud"] + counts[c]["legitimate"] == 0)
    v, t = report["validation"], report["train"]
    ablation_rows = "\n".join(
        metric_row(name + already_zero(name, meta), m["calibrated"])
        for name, m in report["ablations"].items()
    )
    base = meta["baselines"]
    cv_rows = "\n".join(
        f"| {s} | {c['log_loss']} | {c['standard_error']} |"
        for s, c in report["cross_validation_log_loss"].items()
    )
    return f"""# Model card: fusion ({meta["model_version"]})

The evidence ledger added up into one calibrated fraud probability (design p.19-20, PLAN 2.12).
Generated by `python kya.py train fusion` (training/fusion.py); do not edit by hand.

## Intended use

`p_fraud` for the KYA scorer: with the exposure it picks the cost-optimal action under the
brief's matrix, and the final action is never below a rule floor (the model can't relax a
rule). Each evidence item's points are its weight here, times -5/ln 2 (5 points doubles the
odds). The actor class is never an input (p.12, p.14). Sign-ups are not covered: fusion is
degraded for them until cross-session memory exists (PLAN 3.15).

## Data

- Split digest (SHA-256 of {split_file}): `{meta["data_digest"]}`
- Every train and validation session replayed in time order through the state store as the
  live service would score it (training/replay.py); test never read.
  {report["replay"]["decisions"]} decisions, skipped: {report["replay"]["skipped"] or "none"}.
- Train: {t["decisions"]} decisions ({t["real"]} real, the rest fitted-generator copies),
  {t["fraud"]} fraud; payments {t["by_kind"]["payment"]}, other visits {t["by_kind"]["other"]}.
- Validation: {v["calibrated"]["decisions"]} decisions, {v["calibrated"]["fraud"]} fraud
  (calibration and the checks below only).

## Model

- Logistic regression on 0/1 evidence codes plus a baseline per kind of decision; every
  weight bounded by its catalogue direction (risk >= 0, support <= 0, a rule finding at least
  its floor's minimum: block {MIN_RULE_WEIGHT["block"]:.3f}, hold {MIN_RULE_WEIGHT["hold"]:.3f},
  step-up {MIN_RULE_WEIGHT["step_up"]:.3f} log-odds). Fitted by projected gradient (FISTA).
- L2 strength {meta["strength"]}: the strongest within one standard error of the best
  {FOLDS}-fold grouped cross-validation log loss on held-out real train decisions.
- Baselines (log-odds of fraud with no evidence): payment {base["payment"]:+.3f}, other
  {base["other"]:+.3f}.
- Calibration: isotonic on validation, {len(meta["calibration"]["x"])} points, then kept within
  [{meta["p_bounds"][0]:.4f}, {meta["p_bounds"][1]:.4f}]
  (1/(n+2) for n = {meta["validation_decisions"]}); after it each rule finding present still
  adds at least its minimum log-odds, as the engine computes it. Every number below is the
  engine's own p_fraud (engine/fusion.py `fuse`).

| L2 strength | Cross-validation log loss | Standard error |
|---|---|---|
{cv_rows}

## Weights (codes seen in real train decisions)

| Code | Direction | Weight (log-odds) | Points | Fraud | Legitimate |
|---|---|---|---|---|---|
{chr(10).join(rows)}

Never seen in train (at their bound: 0, or a rule's minimum): {", ".join(unseen)}.

## Validation

| | Log loss | Brier | AUC | Calibration error |
|---|---|---|---|---|
{metric_row("Before calibration", v["before_calibration"])}
{metric_row("Calibrated", v["calibrated"])}

The calibrated row is measured on the split the calibration was fitted on, so it is
optimistic. Cheapest action under the cost matrix, before any floor, at the dataset's
prevalence: fraud {actions(v["cheapest_action"]["fraud"])}; legitimate
{actions(v["cheapest_action"]["legitimate"])}. The novelty floor (PLAN 3.3, not built) still
makes every decision at least a step-up.

## Checks for shortcuts (refitted, recalibrated, same strength; validation, calibrated)

| Variant | Log loss | Brier | AUC | Calibration error |
|---|---|---|---|---|
{ablation_rows}

## Limits

- Fraud and actor class are confounded in the data (every bot session is an attack, every
  volunteer session legitimate); the class is kept out, but evidence that only one class
  produces can still carry it. The variants above show how much each suspect group carries.
- Validation is small, so the calibration is coarse and the bounds keep p_fraud away from 0
  and 1. Few agent frauds (5 train, 4 validation real sessions).
- Copies add timing variety, not new behaviour (dataset card §5).
"""
