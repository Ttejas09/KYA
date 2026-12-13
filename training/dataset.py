"""The dataset as training reads it (PLAN 2.8, 3.20): `load_dataset()` and `decision_inputs()`.

training/ may not import simulation/ (AGENTS.md §5), so it reads the split the way any outside
reader would, from the files the dataset builder wrote:

    data/splits/SPLITS.json     the SHA-256 of every session's log and label
    data/splits/manifest.jsonl  each session's split, run, volunteer group and parent (copies)
    data/raw/, data/labels/     the real sessions; data/generated/ the fitted generator's copies

How it works:
1. **Integrity first.** Every log and label, and the manifest itself, is hashed again and
   compared with SPLITS.json; any change since the build stops training (the same check as
   `kya.py dataset check`), so a model is never fitted on data that moved after the split was
   made. The manifest's rows must name exactly SPLITS.json's membership.
2. **Sessions by split.** Dropped sessions (split null) are left out. Test sessions are never
   returned unless asked for by name (`splits=("test",)`), which only evaluation does, once,
   after the freeze (PLAN 4.5).
3. **Groups.** Sessions recorded together share a group (the run, or the volunteers sharing a
   kept customer), and a copy shares its parent's. Cross-validation keeps a group in one fold,
   so a model is never scored on a near twin of something it trained on.
4. **Dataset v2** (decisions/batch-b2.md; `load_dataset(..., version="2")`): v1's train and
   validation sessions plus batch B2 (data/b2), as data/splits_v2/ names them. v1's own check
   runs first, then v2's: v1's SPLITS.json as v2 recorded it, v2's manifest, every B2 file.
5. **Decision inputs.** The scorer decides at each payment, on what had arrived by then
   (`common.scoring_input.scorer_input`), cut at the payment (`engine.score.decision_point`);
   a visit with no payment is decided at its last event. Training reads exactly that, so a
   feature means the same thing at training and at scoring time.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from common.contracts import read_log
from common.scoring_input import bounded, scorer_input
from engine.score import decision_point

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
Event = dict[str, Any]


class DatasetChanged(RuntimeError):
    """A session file changed after the split was built: rebuild or restore it first."""


@dataclass(frozen=True)
class Session:
    session_id: str
    split: str
    label: dict[str, Any]
    log_path: Path
    group: str  # the run, or the volunteer group; a copy carries its parent's
    parent_id: str | None  # a fitted-generator copy's parent; None for a real session
    flags: tuple[str, ...]

    @property
    def generated(self) -> bool:
        return self.parent_id is not None


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def home_of(data_dir: Path, hashes: dict[str, Any]) -> Path:
    return data_dir / "generated" if hashes.get("generated") else data_dir


def integrity_problems(data_dir: Path = DATA) -> list[str]:
    """Every session whose log or label differs from the build's hash."""
    summary_path = data_dir / "splits" / "SPLITS.json"
    if not summary_path.is_file():
        return ["no data/splits/SPLITS.json: run `kya.py dataset build` first"]
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    problems = []
    manifest = data_dir / "splits" / "manifest.jsonl"
    if not manifest.is_file() or sha256(manifest) != summary.get("manifest_sha256"):
        problems.append("data/splits/manifest.jsonl changed after the build")
    for session_id, hashes in summary["files"].items():
        home = home_of(data_dir, hashes)
        for kind, folder, suffix in (("log", "raw", ".jsonl"), ("label", "labels", ".json")):
            path = home / folder / f"{session_id}{suffix}"
            if not path.is_file() or sha256(path) != hashes[kind]:
                problems.append(f"{session_id}: its {kind} changed after the build")
    return problems


def integrity_problems_v2(data_dir: Path = DATA) -> list[str]:
    """v1's check, then every change since v2's build (`kya.py dataset check --v2`)."""
    summary_path = data_dir / "splits_v2" / "SPLITS.json"
    if not summary_path.is_file():
        return ["no data/splits_v2/SPLITS.json: run `kya.py dataset build --v2` first"]
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    problems = integrity_problems(data_dir)
    if sha256(data_dir / "splits" / "SPLITS.json") != summary["v1_splits_sha256"]:
        problems.append("data/splits/SPLITS.json (v1) changed after v2's build")
    if sha256(data_dir / "splits_v2" / "manifest.jsonl") != summary["manifest_sha256"]:
        problems.append("data/splits_v2/manifest.jsonl changed after the build")
    for session_id, hashes in summary["files"].items():
        for kind, folder, suffix in (("log", "raw", ".jsonl"), ("label", "labels", ".json")):
            path = data_dir / "b2" / folder / f"{session_id}{suffix}"
            if not path.is_file() or sha256(path) != hashes[kind]:
                problems.append(f"{session_id}: its {kind} changed after the build")
    return problems


def load_dataset(
    splits: tuple[str, ...] = ("train", "validation"), data_dir: Path = DATA, version: str = "1"
) -> list[Session]:
    """The kept sessions of these splits, in session-id order, after the integrity check."""
    if version not in ("1", "2"):
        raise ValueError(f"no dataset version {version!r}")
    folder = "splits" if version == "1" else "splits_v2"
    check = integrity_problems if version == "1" else integrity_problems_v2
    if problems := check(data_dir):
        raise DatasetChanged(f"{len(problems)} problems; first: {problems[0]}")
    summary = json.loads((data_dir / folder / "SPLITS.json").read_text(encoding="utf-8"))
    v1_files = json.loads((data_dir / "splits" / "SPLITS.json").read_text("utf-8"))["files"]
    rows = [
        json.loads(line)
        for line in (data_dir / folder / "manifest.jsonl").read_text("utf-8").split("\n")
        if line
    ]
    placed = {r["session_id"]: r["split"] for r in rows if r["split"] or version == "1"}
    if placed != summary["membership"] or (version == "1" and len(rows) != len(placed)):
        raise DatasetChanged(f"data/{folder}/manifest.jsonl and SPLITS.json name different splits")
    sessions = []
    for row in rows:
        if row["split"] not in splits:
            continue
        sid = row["session_id"]
        # A B2 session lives in data/b2; a v1 one where v1's build put it.
        home = data_dir / "b2" if row.get("batch") == "B2" else home_of(data_dir, v1_files[sid])
        label = json.loads((home / "labels" / f"{sid}.json").read_text(encoding="utf-8"))
        if label["split"] != row["split"]:
            raise DatasetChanged(f"{sid}: its label and the manifest name different splits")
        group = row["run_id"] or f"volunteers:{row['volunteer_group']}"
        if version == "2" and row.get("card_id"):
            # v2 runs a card several times (B2 repeats, B1 and B2 alike): its runs stay in one
            # cross-validation fold, so near twins never score each other (2026-12-13 review).
            group = f"card:{row['card_id']}"
        sessions.append(
            Session(
                session_id=sid,
                split=row["split"],
                label=label,
                log_path=home / "raw" / f"{sid}.jsonl",
                group=group,
                parent_id=row.get("parent_session_id"),
                flags=tuple(row["flags"]),
            )
        )
    return sorted(sessions, key=lambda s: s.session_id)


def decision_inputs(log: list[Event]) -> list[list[Event]]:
    """What the scorer read at each of the visit's decisions: one per payment, else the end."""
    payments = [e["event_id"] for e in log if e["event_type"] == "transaction"]
    if not payments:
        return [decision_point(bounded(log)[0])]
    return [decision_point(scorer_input(log, event_id)) for event_id in payments]


def read_session_log(session: Session) -> list[Event]:
    return read_log(session.log_path)
