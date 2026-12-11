"""Building the dataset from the merged batch: `python kya.py dataset build | check` (PLAN 2.15).

build_dataset() runs in four stages, and writes nothing until the first three have passed:

1. load every session (sources.py), drop the broken recordings (cleaning.py), split the rest
   (splits.py);
2. run every check (checks.py); a single problem stops the build;
3. if the split is already frozen, refuse any change to who is in which split;
4. write each session's split into its label's `split` field (null for a dropped one), changing
   nothing else in the file, line endings included; then write data/splits/:

       manifest.jsonl  one line per session: its split, why it was dropped, its flags, its run,
                       the agent's operator version, the volunteer group, and for a
                       fitted-generator copy (data/generated/, PLAN 3.20) its parent
       SPLITS.json     counts per split, class and verdict; the framework folds; and the SHA-256
                       of every session's log and label, so any later change is caught

check_dataset() re-hashes every session's log and label (dropped ones too) and finds session
files added since. Training runs it first, so a model is never fitted on data that changed after
the split was made; and a frozen split's build runs it before anything else, so re-hashing can
never approve a change.

Known limit: labels are written one by one, so a build that fails part-way (a locked file) can
leave some labels with their new split; `check` then reports them, and building again repairs it.

`merge` compares labels without `split` (simulation/orchestrator/merge.py), so merging the same
outbox again still works after a build.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections import Counter
from pathlib import Path
from typing import Any

from simulation.dataset.checks import copy_problems, dataset_problems
from simulation.dataset.cleaning import exclusion_reason, session_flags
from simulation.dataset.shortcuts import shortcut_report
from simulation.dataset.sources import (
    DATA,
    DatasetError,
    DatasetSession,
    load_copies,
    load_sessions,
)
from simulation.dataset.splits import VOLUNTEER_SEED, assign_splits, framework_folds
from simulation.generator.moments import account_opened

DATASET_VERSION = "1"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_atomically(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(text, encoding="utf-8", newline="\n")
    os.replace(temporary, path)


def label_with_split(path: Path, split: str | None) -> bytes:
    """The label file's bytes with `split` set, and nothing else changed.

    Run labels were written on Windows with CRLF and volunteers' with LF; each keeps its own.
    """
    text = path.read_bytes().decode("utf-8")
    ending = "\r\n" if "\r\n" in text else "\n"
    label = json.loads(text)
    label["split"] = split
    return (json.dumps(label, indent=1) + "\n").replace("\n", ending).encode("utf-8")


def manifest_row(
    session: DatasetSession, split: str | None, reason: str | None, groups: dict[str, str]
) -> dict[str, Any]:
    return {
        "session_id": session.session_id,
        "split": split,
        "excluded": reason,
        "flags": session_flags(session) if reason is None else [],
        "run_id": session.run_id,
        "operator_version": session.operator_version,
        "volunteer_group": groups.get(session.parent_id or session.session_id),
        "parent_session_id": session.parent_id,
    }


def counts(kept: list[DatasetSession], splits: dict[str, str]) -> dict[str, Any]:
    """How many sessions of each class and verdict each split holds."""
    table: dict[str, Counter[str]] = {split: Counter() for split in ("train", "validation", "test")}
    for session in kept:
        if session.session_id not in splits:
            continue
        verdict = "fraud" if session.label["is_fraud"] else "legitimate"
        table[splits[session.session_id]][f"{session.label['actor_class']} {verdict}"] += 1
    return {split: dict(sorted(c.items())) for split, c in table.items()}


def build_dataset(data_dir: Path = DATA, freeze: bool = False) -> dict[str, Any]:
    """Clean, split, check and write the dataset; returns SPLITS.json's summary."""
    sessions = load_sessions(data_dir)
    reasons = {s.session_id: exclusion_reason(s) for s in sessions}
    kept = [s for s in sessions if reasons[s.session_id] is None]
    splits, groups = assign_splits(kept)
    problems = dataset_problems(kept, splits)
    # The fitted generator's copies (PLAN 3.20) join train after the real split is dealt, so
    # they can never change where a real session goes.
    real = {s.session_id: s for s in sessions}
    copies = load_copies(data_dir, real)
    for copy in copies:
        problems += copy_problems(copy, real[copy.parent_id], splits.get(copy.parent_id))
        splits[copy.session_id] = "train"
        reasons[copy.session_id] = None
    if problems:
        raise DatasetError(f"{len(problems)} problems, nothing written; first: {problems[0]}")

    out = data_dir / "splits"
    before = out / "SPLITS.json"
    previous = json.loads(before.read_text(encoding="utf-8")) if before.is_file() else {}
    membership = {sid: splits.get(sid) for sid in sorted(reasons)}
    if previous.get("frozen"):
        if previous["membership"] != membership:
            raise DatasetError("the split is frozen: who is in which split can no longer change")
        # Re-hashing a changed file would approve the change, so a frozen build checks first.
        if changed := check_dataset(data_dir):
            raise DatasetError(
                f"the split is frozen and {len(changed)} files changed: {changed[0]}"
            )

    # Every check has passed: now the labels, then the manifest and the summary.
    for session in sessions:
        data = label_with_split(session.label_path, splits.get(session.session_id))
        if session.label_path.read_bytes() != data:
            session.label_path.write_bytes(data)
    everything = sessions + copies
    rows = [
        manifest_row(s, splits.get(s.session_id), reasons[s.session_id], groups) for s in everything
    ]
    write_atomically(out / "manifest.jsonl", "".join(json.dumps(r) + "\n" for r in rows))
    summary = {
        # Training reads groups, runs and parents from the manifest, so it is pinned too.
        "manifest_sha256": sha256(out / "manifest.jsonl"),
        "dataset_version": DATASET_VERSION,
        "frozen": freeze or bool(previous.get("frozen")),
        "volunteer_seed": VOLUNTEER_SEED,
        "counts": counts(kept, splits),  # real sessions only
        "generated": counts(copies, splits)["train"],  # the fitted generator's, train only
        "excluded": dict(sorted(Counter(r for r in reasons.values() if r).items())),
        "folds": framework_folds(kept + copies, splits),
        "membership": membership,
        # Every session, dropped ones too: a dropped label edited to say "train" must be caught.
        "files": {
            s.session_id: {"log": sha256(s.log_path), "label": sha256(s.label_path)}
            | ({"generated": True} if s.parent_id else {})
            for s in everything
        },
    }
    write_atomically(before, json.dumps(summary, indent=1) + "\n")
    return summary


def write_shortcut_report(data_dir: Path = DATA) -> dict[str, Any]:
    """The shortcut checks (shortcuts.py) on the built split -> data/splits/SHORTCUTS.json."""
    if problems := check_dataset(data_dir):
        raise DatasetError(f"{len(problems)} files changed since the build: {problems[0]}")
    summary = json.loads((data_dir / "splits" / "SPLITS.json").read_text(encoding="utf-8"))
    sessions = load_sessions(data_dir)
    opened = account_opened(data_dir)
    report = shortcut_report(sessions, summary["membership"], opened)
    write_atomically(data_dir / "splits" / "SHORTCUTS.json", json.dumps(report, indent=1) + "\n")
    return report


def check_dataset(data_dir: Path = DATA) -> list[str]:
    """Every session file that changed, vanished or appeared since the build, by session id."""
    summary_path = data_dir / "splits" / "SPLITS.json"
    if not summary_path.is_file():
        return ["no data/splits/SPLITS.json: run `kya.py dataset build` first"]
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    problems = []
    manifest = data_dir / "splits" / "manifest.jsonl"
    if not manifest.is_file() or sha256(manifest) != summary.get("manifest_sha256"):
        problems.append("data/splits/manifest.jsonl changed after the build")
    for session_id, hashes in summary["files"].items():
        home = data_dir / "generated" if hashes.get("generated") else data_dir
        for kind, folder, suffix in (("log", "raw", ".jsonl"), ("label", "labels", ".json")):
            path = home / folder / f"{session_id}{suffix}"
            if not path.is_file() or sha256(path) != hashes[kind]:
                problems.append(f"{session_id}: its {kind} changed after the build")
    on_disk: set[str] = set()
    for home in (data_dir, data_dir / "generated"):
        on_disk |= {p.stem for p in (home / "labels").glob("S-*.json")}
        on_disk |= {p.name.removesuffix(".jsonl") for p in (home / "raw").glob("S-*.jsonl")}
    for session_id in sorted(on_disk - summary["files"].keys()):
        problems.append(f"{session_id}: not in the split (added after the build)")
    return problems
