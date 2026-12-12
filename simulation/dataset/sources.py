"""Where each session of the dataset comes from (PLAN 2.15): `load_sessions(data_dir)`.

One session's facts are spread over five places in the merged batch:

    data/raw/<session>.jsonl                  its log (what the scorer reads)
    data/labels/<session>.json                its label (never read by the scorer)
    data/runs.jsonl                           its run: the plan's time window, scenario, verdict
    data/labels/humans/sessions.jsonl         or its volunteer visit: person and kept customer
    data/runs/<laptop>/runs/<run>/actor.out   what an agent printed while it ran

`load_sessions` joins them into one `DatasetSession` per labelled session, so cleaning and
splitting work on one record each and never go back to the files. It refuses a batch where a
log has no label, a session belongs to no run and no visit, or a session is listed twice:
every session of the dataset must have exactly one known origin.

`load_copies` adds the fitted generator's copies (data/generated/, PLAN 3.20), each carrying its
parent's run facts, so the checks treat a copy like the session it came from.

It never opens the attack cards. Of an agent's `actor.out` it reads only two fixed markers
(`run_markers`), because that output can quote the pages the agent saw, attack text included.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"

# browser-use 0.13.14 rejected Haiku's step when it came nested under the tool's name
# ({"AgentOutput": {...}}) and printed the rejected value; fixed at 17:42 on 2026-12-11
# (decisions/agents-on-claude-haiku.md). Other rejected replies (an invented field) look different.
NESTED_REPLY = re.compile(r"input_value=\{['\"]AgentOutput['\"]")
# The first line of a Claude run (actors/agents/__main__.py); runs before it had version 1.
OPERATOR_LINE = re.compile(r"operator version (\d+)")


class DatasetError(ValueError):
    """The merged data can't be built into a dataset. The message names a session or run."""


@dataclass(frozen=True)
class DatasetSession:
    """Everything the builder knows about one labelled session."""

    session_id: str
    label: dict[str, Any]
    log_path: Path
    label_path: Path
    run_id: str | None = None  # the run that made it; None for a volunteer's visit
    window: str | None = None  # the run plan's time window (decisions/orchestrator.md §1)
    card_id: str | None = None  # the attack card; a card's attack and twin share it
    run_is_fraud: bool | None = None  # the run record's own verdict, checked against the label
    customer_id: str | None = None  # a volunteer's kept customer (assumption B25)
    visit_id: str | None = None  # a volunteer's visit: the first session id of its row
    nested_reply_rejected: bool = False  # hit by the browser-use bug above
    operator_version: str | None = None  # Claude runs only: "1" or "2"
    parent_id: str | None = None  # a fitted-generator copy's parent (PLAN 3.20); None if real


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    # Split on line feeds only: a U+2028 inside a string is not a line end (contract 1.10.1).
    return [json.loads(line) for line in path.read_text(encoding="utf-8").split("\n") if line]


def run_folders(data_dir: Path) -> dict[str, Path]:
    """Each run's working folder, on whichever laptop's runner made it."""
    folders: dict[str, Path] = {}
    for folder in sorted((data_dir / "runs").glob("*/runs/R-*")):
        if folder.name in folders:
            raise DatasetError(f"{folder.name}: a run folder on two laptops")
        folders[folder.name] = folder
    return folders


def run_markers(
    run_id: str | None, folders: dict[str, Path], label: dict[str, Any]
) -> tuple[bool, str | None]:
    """The two facts the dataset needs from an agent's own output: the bug, and the operator.

    The text is searched and dropped: nothing from it is printed, kept or returned.
    """
    folder = folders.get(run_id or "")
    if folder is None or not (folder / "actor.out").is_file():
        raise DatasetError(f"{run_id}: the agent's actor.out is missing")
    text = (folder / "actor.out").read_text(encoding="utf-8", errors="replace")
    nested = label["framework"] == "browser-use" and NESTED_REPLY.search(text) is not None
    version = None
    if str(label["model"]).startswith("claude-"):
        first_lines = "\n".join(text.split("\n")[:5])
        found = OPERATOR_LINE.search(first_lines)
        version = found.group(1) if found else "1"
    return nested, version


def session_origins(data_dir: Path, labelled: set[str]) -> dict[str, dict[str, Any]]:
    """For every session, the facts of the one run or volunteer visit that made it."""
    origins: dict[str, dict[str, Any]] = {}

    def claim(session_id: str, facts: dict[str, Any]) -> None:
        if session_id in origins:
            raise DatasetError(f"{session_id}: listed twice")
        if session_id not in labelled:
            raise DatasetError(f"{session_id}: listed, but has no label")
        origins[session_id] = facts

    # Runs: a card run's scenario is card.<card id>.<attack|twin>; only the card id is kept.
    for run in read_jsonl(data_dir / "runs.jsonl"):
        scenario = run["scenario_id"]
        card = scenario.split(".")[1] if scenario.startswith("card.") else None
        for session in run["sessions"]:
            facts = {"run_id": run["run_id"], "window": run["window"], "card_id": card}
            claim(session["session_id"], facts | {"run_is_fraud": session["is_fraud"]})

    # Volunteers: one row per visit, naming the person's kept customer.
    visits = data_dir / "labels" / "humans" / "sessions.jsonl"
    for visit in read_jsonl(visits) if visits.is_file() else []:
        for session_id in visit["session_ids"]:
            facts = {"customer_id": visit["customer_id"], "visit_id": visit["session_ids"][0]}
            claim(session_id, facts)

    unclaimed = sorted(labelled - origins.keys())
    if unclaimed:
        raise DatasetError(f"{unclaimed[0]}: in no run record and no volunteer row")
    return origins


def load_sessions(data_dir: Path = DATA, runs_from: Path | None = None) -> list[DatasetSession]:
    """Every labelled session of the merged batch, in session-id order. `runs_from` is the
    folder holding `runs/` (the laptops' run folders), when it isn't data_dir: B2 is merged
    into data/b2, but its runners worked in data/runs/B2-* (decisions/batch-b2.md)."""
    labels = {path.stem: path for path in (data_dir / "labels").glob("S-*.json")}
    logs = {path.name.removesuffix(".jsonl"): path for path in (data_dir / "raw").glob("S-*.jsonl")}
    if labels.keys() != logs.keys():
        odd = sorted(labels.keys() ^ logs.keys())[0]
        raise DatasetError(f"{odd}: a log without a label, or a label without a log")

    origins = session_origins(data_dir, set(labels))
    folders = run_folders(runs_from or data_dir)
    sessions = []
    for session_id in sorted(labels):
        label = json.loads(labels[session_id].read_text(encoding="utf-8"))
        if label["session_id"] != session_id:
            raise DatasetError(f"{session_id}: the label inside names another session")
        facts = origins[session_id]
        nested, version = False, None
        if label["actor_class"] == "llm_agent":
            nested, version = run_markers(facts.get("run_id"), folders, label)
        sessions.append(
            DatasetSession(
                session_id=session_id,
                label=label,
                log_path=logs[session_id],
                label_path=labels[session_id],
                nested_reply_rejected=nested,
                operator_version=version,
                **facts,
            )
        )
    return sessions


def load_copies(data_dir: Path, real: dict[str, DatasetSession]) -> list[DatasetSession]:
    """The fitted generator's copies in data/generated/, each joined to its real parent."""
    rows_file = data_dir / "generated" / "copies.jsonl"
    if not rows_file.is_file():
        return []
    copies = []
    for row in read_jsonl(rows_file):
        session_id, parent = row["session_id"], real.get(row["parent_session_id"])
        if parent is None:
            raise DatasetError(f"{session_id}: its parent is not a recorded session")
        if session_id in real:
            raise DatasetError(f"{session_id}: a copy with a recorded session's id")
        label_path = data_dir / "generated" / "labels" / f"{session_id}.json"
        log_path = data_dir / "generated" / "raw" / f"{session_id}.jsonl"
        if not label_path.is_file() or not log_path.is_file():
            raise DatasetError(f"{session_id}: a copy without its log or label")
        label = json.loads(label_path.read_text(encoding="utf-8"))
        copies.append(
            replace(
                parent,
                session_id=session_id,
                label=label,
                log_path=log_path,
                label_path=label_path,
                parent_id=parent.session_id,
            )
        )
    return copies
