"""Shared look and pinned data reads for the books' charts (matplotlib, SVG with live text).

Every chart script is run by build.py as:  python <script> --pin <commit> --out <file.svg>
Data comes from the pinned commit (git_json / git_text), never from the working tree. A chart
that calls our own functions (for example common/decision_math.py) must call
require_pinned_tree() first, so the code it imports is the pinned code.

The look follows the dataviz rules: thin marks, a recessive grid, one axis, direct labels on a
few points, text in ink (never in a series colour), lane and action colours only for lanes and
actions. Text stays live in the SVG (svg.fonttype none) and is set in IBM Plex Sans by the page.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import subprocess
from pathlib import Path

import matplotlib

matplotlib.use("svg")
import matplotlib.pyplot as plt  # noqa: E402

REPO = Path(__file__).resolve().parents[4]
INK, MUTED, SUBTLE, LINE = "#14211C", "#4A5A53", "#6A7A73", "#DCE3DF"
JADE = "#0F5C47"
LANES = {
    "actor": "#257de0",
    "authenticity": "#7b3fa0",
    "authority": "#b8860b",
    "allegiance": "#c2185b",
    "context": "#00a888",
}
ACTIONS = {"allow": "#2a8c6a", "step_up": "#e8a33d", "hold": "#c25418", "block": "#8f2412"}
MM = 1 / 25.4


def chart_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pin", required=True)
    parser.add_argument("--out", required=True)
    return parser.parse_args()


def git_text(pin: str, path: str) -> str:
    return subprocess.run(
        ["git", "-C", str(REPO), "show", f"{pin}:{path}"], capture_output=True, check=True
    ).stdout.decode("utf-8")


def git_json(pin: str, path: str) -> object:
    return json.loads(git_text(pin, path))


def require_pinned_tree(pin: str) -> None:
    """Charts that import our code must import the pinned code: build.py runs every chart inside
    the private copy of the pin (capture.pin_tree), and this checks that it did."""
    marker = Path.cwd() / ".kya-books-pin"
    if not marker.exists() or marker.read_text(encoding="utf-8").strip() != pin:
        raise SystemExit("this chart imports repo code: run it through build.py (the pinned copy)")


def figure(width_mm: float = 160, height_mm: float = 70):  # type: ignore[no-untyped-def]
    logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
    plt.rcParams.update(
        {
            "svg.fonttype": "none",
            "font.family": ["IBM Plex Sans", "DejaVu Sans"],
            "font.size": 8,
            "text.color": INK,
            "axes.edgecolor": SUBTLE,
            "axes.labelcolor": MUTED,
            "axes.linewidth": 0.6,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "axes.axisbelow": True,
            "grid.color": LINE,
            "grid.linewidth": 0.6,
            "xtick.color": SUBTLE,
            "ytick.color": SUBTLE,
            "xtick.labelcolor": MUTED,
            "ytick.labelcolor": MUTED,
            "xtick.major.width": 0.6,
            "ytick.major.width": 0.6,
            "lines.linewidth": 1.5,
            "lines.solid_capstyle": "round",
            "svg.hashsalt": "kya-books",  # stable ids, so a rebuild gives the same file
        }
    )
    return plt.subplots(figsize=(width_mm * MM, height_mm * MM))


def save(fig, out: str) -> None:  # type: ignore[no-untyped-def]
    fig.savefig(out, format="svg", bbox_inches="tight", pad_inches=0.02, metadata={"Date": None})
    plt.close(fig)
    text = Path(out).read_text(encoding="utf-8")
    # matplotlib measured with whatever font it found; the page sets every label in Plex Sans
    text = re.sub(r"font-family:[^;\"']*(?=[;\"'])", "font-family:'IBM Plex Sans'", text)
    text = re.sub(r"font-family=\"[^\"]*\"", 'font-family="IBM Plex Sans"', text)
    Path(out).write_text(text, encoding="utf-8", newline="\n")
