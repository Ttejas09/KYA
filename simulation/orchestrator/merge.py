"""Combining the laptops' outboxes into data/: `python kya.py merge <outbox zips>` (PLAN 2.1).

Each laptop ran part of one batch and packed an outbox (runner.py). Merging checks that the
parts belong together before anything is written:

- one batch: the same batch seed, world and salt fingerprint on every laptop (device ids hashed
  with different salts would look like different devices);
- the same batch as anything merged into data/ before (run_world.json keeps its seed, world
  and salt fingerprint), so two batches never mix;
- every file is a plain session file name (nothing that could reach outside data/);
- every session has a log and a label, the label passes the label contract and the log the
  event contract, and no session or run appears twice with different content;

then writes

    data/raw/<session>.jsonl        the logs (what the scorer reads)
    data/labels/<session>.json      the labels (never read by the scorer)
    data/runs.jsonl                 every run's record, in simulated-time order
    data/state/run_world.json       the world edits the runs used, for the state store (2.6)

Merging is repeatable: a laptop that uploads again adds its new runs, and a file already there
with the same bytes is left alone. A file already there with other bytes stops the merge, and
every check runs before the first file is written, so a refused merge leaves data/ untouched.
"""

from __future__ import annotations

import json
import os
import re
import zipfile
from pathlib import Path
from typing import Any

from common.contracts import label_problems, session_problems
from simulation.orchestrator.edits import merge_edits

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
BATCH_FIELDS = ("batch_seed", "world_digest", "salt_fingerprint")
SESSION_FILE = re.compile(r"S-[A-Za-z0-9_-]{1,64}\.jsonl?")  # the bank's session ids


class MergeError(ValueError):
    pass


def read_outbox(path: Path) -> dict[str, Any]:
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        files = {name: archive.read(name) for name in names if not name.endswith("/")}
    return {
        "machine": json.loads(files["machine.json"]),
        "edits": json.loads(files["edits.json"]),
        "runs": [json.loads(line) for line in files["runs.jsonl"].decode().split("\n") if line],
        "raw": {n.removeprefix("raw/"): b for n, b in files.items() if n.startswith("raw/")},
        "labels": {
            n.removeprefix("labels/"): b for n, b in files.items() if n.startswith("labels/")
        },
    }


def check_together(boxes: list[dict[str, Any]]) -> None:
    for field in BATCH_FIELDS:
        values = {box["machine"][field] for box in boxes}
        if len(values) > 1:
            raise MergeError(f"the outboxes disagree on {field}: not one batch")


def check_box(box: dict[str, Any]) -> None:
    for name in [*box["raw"], *box["labels"]]:
        if not SESSION_FILE.fullmatch(name):
            raise MergeError(f"{box['machine']['machine']}: not a session file name")
    logs = {name.removesuffix(".jsonl") for name in box["raw"]}
    labels = {name.removesuffix(".json") for name in box["labels"]}
    if logs != labels:
        missing = sorted(logs ^ labels)[:3]
        raise MergeError(f"{box['machine']['machine']}: sessions without a log or label {missing}")
    for name, data in box["labels"].items():
        label = json.loads(data)
        problems = label_problems(label)
        if problems:
            raise MergeError(f"label {name}: {problems[0]}")
        if label["session_id"] != name.removesuffix(".json"):
            raise MergeError(f"label {name}: names another session")
    for name, data in box["raw"].items():
        events = [json.loads(line) for line in data.decode("utf-8").split("\n") if line.strip()]
        problems = session_problems(events)
        if problems:
            raise MergeError(f"log {name}: {problems[0]}")
        if {e["session_id"] for e in events} != {name.removesuffix(".jsonl")}:
            raise MergeError(f"log {name}: names another session")


def without_split(data: bytes) -> dict[str, Any]:
    label = json.loads(data)
    label.pop("split", None)
    return label


def is_new(path: Path, data: bytes, is_label: bool = False) -> bool:
    """True if the file isn't there yet, False if the same bytes are; other bytes stop the merge.

    A label is compared without `split`: the dataset builder (PLAN 2.15) writes it into the label
    after the merge, so merging the same outbox again must still find the label unchanged.
    """
    if path.is_file():
        here = path.read_bytes()
        if here != data and not (is_label and without_split(here) == without_split(data)):
            raise MergeError(f"{path.name} already exists with other content")
        return False
    return True


def write_atomically(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(text, encoding="utf-8", newline="\n")
    os.replace(temporary, path)


def add_plan_edits(have: dict[str, Any] | None, more: dict[str, Any]) -> dict[str, Any]:
    """One batch's plan edits. B1's laptops all share one plan, so their edits are equal; a
    later part of a batch (B2's pilot, then its new cards) brings its own, which are added,
    unless both renumber one customer's bill (two consumer numbers for one bill: refused)."""
    if have is None or have == more:
        return more
    taken = {tuple(pair) for pair in have.get("card_bills", [])}
    again = [pair for pair in more.get("card_bills", []) if tuple(pair) in taken]
    if again:
        raise MergeError(f"two plans renumber the same bills: {sorted(map(tuple, again))}")
    combined = {}
    for name in sorted(set(have) | set(more)):
        items = list(have.get(name, []))
        combined[name] = items + [item for item in more.get(name, []) if item not in items]
    return combined


def merge(outboxes: list[Path], data_dir: Path = DATA) -> dict[str, int]:
    boxes = [read_outbox(path) for path in outboxes]
    if not boxes:
        raise MergeError("no outboxes given")
    check_together(boxes)
    for box in boxes:
        check_box(box)

    runs_file = data_dir / "runs.jsonl"
    runs: dict[str, dict[str, Any]] = {}
    if runs_file.is_file():
        for line in runs_file.read_text(encoding="utf-8").split("\n"):
            if line:
                record = json.loads(line)
                runs[record["run_id"]] = record
    world_file = data_dir / "state" / "run_world.json"
    world = json.loads(world_file.read_text(encoding="utf-8")) if world_file.is_file() else {}
    batch = {field: boxes[0]["machine"][field] for field in BATCH_FIELDS}
    if world.get("batch", batch) != batch:
        raise MergeError("data/ already holds another batch (seed, world or salt differ)")
    world["batch"] = batch
    # Every check first; nothing is written until the whole merge is known to be good.
    to_write: dict[Path, bytes] = {}
    written = {"logs": 0, "labels": 0, "runs": 0}
    for box in boxes:
        for record in box["runs"]:
            if record["run_id"] in runs and runs[record["run_id"]] != record:
                raise MergeError(f"{record['run_id']} was recorded twice, differently")
            written["runs"] += record["run_id"] not in runs
            runs[record["run_id"]] = record
        for folder, kind in (("raw", "logs"), ("labels", "labels")):
            for name, data in box[folder].items():
                path = data_dir / folder / name
                if to_write.get(path, data) != data:
                    raise MergeError(f"{name} comes twice, with different content")
                if path not in to_write and is_new(path, data, is_label=kind == "labels"):
                    to_write[path] = data
                    written[kind] += 1
        world["plan"] = add_plan_edits(world.get("plan"), box["edits"]["plan"])
        world.setdefault("cards", {})
        merge_edits(world["cards"], box["edits"]["cards"])

    for path, data in to_write.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    ordered = sorted(runs.values(), key=lambda r: (r["at_ms"], r["run_id"]))
    write_atomically(runs_file, "".join(json.dumps(r) + "\n" for r in ordered))
    write_atomically(world_file, json.dumps(world, indent=1) + "\n")
    return written
