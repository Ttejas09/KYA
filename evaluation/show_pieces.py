"""Show pieces for the judges (PLAN 4.9, design p.28): the decision map, the electricity-bill
hijack replay with the trust line falling at the injection, and the latency histogram.

Actions are ordered (allow -> block), so they share one blue ramp, light to dark (validated
with the dataviz ordinal check: monotone lightness, the light end clears 2:1 on white).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from common.decision_math import ACTIONS, cost_optimal_action  # noqa: E402
from engine import decision_time, score  # noqa: E402
from engine.tests.golden_store import golden_view  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ACTION_COLOURS = dict(zip(ACTIONS, ("#84b9f3", "#338ced", "#1b64be", "#0e3d7e"), strict=True))
WORDS = {"allow": "allow", "step_up": "step-up", "hold": "hold", "block": "block"}
INK, MUTED, GRID = "#1f1f1f", "#5f5f5f", "#e6e6e6"


def style(ax) -> None:
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color(MUTED)
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.grid(color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def decision_map(points: list[tuple[float, float, str]], path: Path, title: str) -> None:
    """Fraud probability against amount, coloured by action, over the cost-optimal regions."""
    fig, ax = plt.subplots(figsize=(8, 5), dpi=150)
    xs = np.logspace(1, 6, 240)
    ps = np.linspace(0.001, 0.999, 240)
    grid = np.array([[ACTIONS.index(cost_optimal_action(p, x)) for x in xs] for p in ps])
    ax.contourf(
        xs, ps, grid, levels=[-0.5, 0.5, 1.5, 2.5, 3.5], colors=list(ACTION_COLOURS.values()),
        alpha=0.12,
    )  # fmt: skip
    for action in ACTIONS:
        mine = [(a, p) for a, p, act in points if act == action]
        if mine:
            a, p = zip(*mine, strict=True)
            ax.scatter(
                a, p, s=22, color=ACTION_COLOURS[action], edgecolor="white", linewidth=1,
                label=f"{WORDS[action]} ({len(mine)})", zorder=3,
            )  # fmt: skip
    ax.set_xscale("log")
    ax.set_xlim(10, 1e6)
    ax.set_ylim(0, 1)
    ax.set_xlabel("Amount at risk (₹, log scale)", color=INK)
    ax.set_ylabel("p_fraud", color=INK)
    ax.set_title(title, color=INK, fontsize=11, loc="left")
    style(ax)
    ax.legend(title="KYA's action", frameon=False, fontsize=9, title_fontsize=9)
    fig.text(
        0.01, 0.01, "Shading: the brief's cost-optimal action at each point. Dots above it: a "
        "rule, novelty or degraded floor made it stricter.", fontsize=7.5, color=MUTED,
    )  # fmt: skip
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(path)
    plt.close(fig)


def hijack_replay(path: Path) -> dict[str, Any]:
    """Golden G03 scored at every event: the trust score as the visit unfolds, with the flagged
    payment-request note marked. Prefixes the engine refuses (too few reasons) are skipped."""
    folder = next((ROOT / "contracts" / "golden").glob("G03*"))
    log = json.loads((folder / "log.json").read_text("utf-8"))
    facts = json.loads((folder / "expected.json").read_text("utf-8"))["store_facts"]
    start = log[0]["timestamp_ms"]
    trail = []
    for n in range(3, len(log) + 1):
        prefix = log[:n]
        try:
            d = score(prefix, golden_view(facts, prefix))
        except ValueError:
            continue
        trail.append(((decision_time(prefix) - start) / 1000, d["agent_trust_score"], d["action"]))
    flagged = next(
        e for e in log if e["event_type"] == "content_view" and e["content_view"]["injection_flag"]
    )
    at = (flagged["timestamp_ms"] - start) / 1000
    fig, ax = plt.subplots(figsize=(8, 4), dpi=150)
    t, s, _ = zip(*trail, strict=True)
    ax.plot(t, s, color=ACTION_COLOURS["hold"], linewidth=2, drawstyle="steps-post")
    ax.axvline(at, color=MUTED, linewidth=1, linestyle="--")
    ax.annotate(
        "payment-request note\nflagged as an injection", (at, 95), xytext=(6, 0),
        textcoords="offset points", fontsize=8.5, color=INK, va="top",
    )  # fmt: skip
    ax.annotate(
        f"final: {WORDS[trail[-1][2]]}, score {trail[-1][1]}", (t[-1], s[-1]),
        xytext=(-6, 10), textcoords="offset points", ha="right", fontsize=8.5, color=INK,
    )  # fmt: skip
    ax.set_ylim(0, 100)
    ax.set_xlabel("Seconds into the visit", color=INK)
    ax.set_ylabel("Agent trust score (0-100)", color=INK)
    ax.set_title("Electricity-bill hijack (golden G03): trust over the visit", color=INK,
                 fontsize=11, loc="left")  # fmt: skip
    style(ax)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return {"points": len(trail), "injection_s": at, "final": trail[-1]}


def latency_histogram(latency_json: Path, path: Path) -> dict[str, Any] | None:
    data = json.loads(latency_json.read_text("utf-8"))
    samples = data.get("samples_total_ms")
    if not samples:
        return None
    fig, ax = plt.subplots(figsize=(8, 4), dpi=150)
    ax.hist(samples, bins=np.arange(0, max(samples) + 1, 0.5), color=ACTION_COLOURS["step_up"],
            edgecolor="white", linewidth=0.6)  # fmt: skip
    total = data["total_ms"]
    for name, colour in (("p50", MUTED), ("p95", INK), ("p99", INK)):
        ax.axvline(total[name], color=colour, linewidth=1, linestyle="--")
        ax.annotate(f"{name} {total[name]:.1f} ms", (total[name], ax.get_ylim()[1] * 0.92),
                    xytext=(4, 0), textcoords="offset points", fontsize=8, color=INK)  # fmt: skip
    ax.set_xlabel("Scoring latency, body in -> answer ready (ms)", color=INK)
    ax.set_ylabel("Decisions", color=INK)
    cpu = data["machine"]["cpu"]
    ax.set_title(f"{len(samples):,} decisions on {cpu}: target p95 <= 30 ms, limit 100 ms",
                 color=INK, fontsize=10, loc="left")  # fmt: skip
    style(ax)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return {"decisions": len(samples), **total}
