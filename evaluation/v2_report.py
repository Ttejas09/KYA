"""Fusion retrained on hijacked agents (fusion-2.0.0, models/fusion_v2), not deployed: its results
beside the live model's (fusion-1.0.0). `python kya.py eval v2-report` -> results/v2_retrained/
(REPORT.md, summary.json). decisions/batch-b2.md says why it stays undeployed.

Nothing here reads a test split again. It gathers numbers already computed once:
- v2's single test read (results/fusion_v2/test.json: both models, 95% intervals);
- the validation gate (results/fusion_v2/metrics.json: before calibration, both models);
and adds what each model decides on the 11 golden sessions, through the same lanes.
v1's frozen results (results/evaluation/, tag results-freeze-faca1c00) are never written.
"""

from __future__ import annotations

import json
from typing import Any

from engine.fusion import MODEL_PATH, load_fusion_model
from engine.score import decide, ledger_of
from engine.tests.golden_store import golden_view
from training.dataset import ROOT

OUT = ROOT / "results" / "v2_retrained"
V2_MODEL = ROOT / "models" / "fusion_v2" / "model.json"
GOLDEN = ROOT / "contracts" / "golden"
TEST_KEYS = {
    "roc_auc/full": "ROC-AUC",
    "pr_auc/full": "PR-AUC",
    "cost_per_1000/KYA/dataset": "cost per 1,000 sessions (₹, dataset prevalence)",
    "reason_coverage": "decisions with 3+ reasons",
}


def golden_rows() -> list[dict[str, Any]]:
    models = {"live": load_fusion_model(MODEL_PATH), "retrained": load_fusion_model(V2_MODEL)}
    rows = []
    for folder in sorted(p for p in GOLDEN.iterdir() if p.is_dir()):
        expected = json.loads((folder / "expected.json").read_text("utf-8"))
        log = json.loads((folder / "log.json").read_text("utf-8"))
        lanes = ledger_of(log, golden_view(expected.get("store_facts", {}), log), [])
        row: dict[str, Any] = {"golden": folder.name, "min_action": expected.get("min_action")}
        for name, model in models.items():
            try:
                d = decide(lanes, log, fusion_model=model)
            except ValueError:  # fewer than 3 reasons: the service's 503
                row[name] = None
                continue
            top = d["details"]["evidence"][0]
            row[name] = {
                "action": d["action"],
                "score": d["agent_trust_score"],
                "allegiance": round(d["details"]["lane_scores"]["allegiance"], 1),
                "top_reason": f"{top['lane']}: {top['code']}",
            }
        rows.append(row)
    return rows


def ci(v: dict[str, Any]) -> str:
    value, interval = v["value"], v.get("ci95")
    text = f"{value:,.3f}" if isinstance(value, float) and value < 10 else f"{value:,.0f}"
    if interval:
        lo, hi = interval
        text += f" [{lo:,.3f}, {hi:,.3f}]" if value < 10 else f" [{lo:,.0f}, {hi:,.0f}]"
    return text


def write_report() -> dict[str, Any]:
    test = json.loads((ROOT / "results" / "fusion_v2" / "test.json").read_text("utf-8"))
    train = json.loads((ROOT / "results" / "fusion_v2" / "metrics.json").read_text("utf-8"))
    live, retrained = load_fusion_model(MODEL_PATH), load_fusion_model(V2_MODEL)
    goldens = golden_rows()
    summary = {
        "live_model": {"version": live.version, "fingerprint": live.fingerprint},
        "retrained_model": {"version": retrained.version, "fingerprint": retrained.fingerprint},
        "v2_test": test["models"],
        "v2_test_rule_verdict": test["verdict"],
        "validation_gate": train["gate"],
        "validation_before_calibration": {
            model: {part: m["before_calibration"]["auc"] for part, m in parts.items()}
            for model, parts in train["comparison"].items()
        },
        "goldens": goldens,
    }
    old, new = test["models"]["fusion-1.0.0"], test["models"]["fusion-2.0.0"]
    lines = [
        "# Fusion retrained on hijacked agents: results (not deployed)",
        "",
        f"Retrained: `{retrained.version}` (`{retrained.fingerprint[:8]}`), on dataset v2:",
        "v1's train and validation plus batch B2's hijacked agents. Live: "
        f"`{live.version}` (`{live.fingerprint[:8]}`). Actor models, novelty and every rule are",
        "the same in both. KYA's headline results are v1's frozen ones (results/evaluation/).",
        "",
        "## v2 blind test (148 sessions, 9 fraud; read once; 95% intervals)",
        "",
        "| Metric | live (fusion-1.0.0) | retrained (fusion-2.0.0) |",
        "|---|---|---|",
    ]
    lines += [f"| {label} | {ci(old[k])} | {ci(new[k])} |" for k, label in TEST_KEYS.items()]
    lines += [
        "",
        "Retrained, it ranks hijacks better (AUC up) but holds and blocks more legitimate",
        "payments (cost up): hijacked agents look like normal payments, so it stopped treating",
        '"looks normal" as safe. By the rule fixed before the test read (AUC no lower and cost',
        "no higher), it is not deployed. On this agent-only test the rule-based baseline",
        f"costs ₹{old['cost_per_1000/rule baseline (v1.0.0)/dataset']['value']:,.0f} per 1,000.",
        "",
        "## Validation gate (ROC-AUC before calibration)",
        "",
        "| Validation set | live (1.0.0) | retrained (2.0.0) |",
        "|---|---|---|",
    ]
    gate = summary["validation_before_calibration"]
    for part in gate["fusion-1.0.0"]:
        lines.append(
            f"| {part} | {gate['fusion-1.0.0'][part]:.3f} | {gate['fusion-2.0.0'][part]:.3f} |"
        )
    lines += [
        "",
        "## The 11 golden sessions",
        "",
        "| Golden | at least | live | retrained | allegiance (retrained) | top reason |",
        "|---|---|---|---|---|---|",
    ]
    for r in goldens:
        a, b = r["live"], r["retrained"]

        def cell(x):
            return f"{x['action']} ({x['score']})" if x else "503 (step-up)"

        lines.append(
            f"| {r['golden']} | {r['min_action']} | {cell(a)} | {cell(b)} | "
            f"{b['allegiance'] if b else '-'} | {b['top_reason'] if b else '-'} |"
        )
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1) + "\n", "utf-8", newline="\n")
    (OUT / "REPORT.md").write_text("\n".join(lines) + "\n", "utf-8", newline="\n")
    return summary
