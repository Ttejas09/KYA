"""Dataset v2 (decisions/batch-b2.md): v1's train and validation, plus batch B2.

`python kya.py dataset build --v2 [--freeze]` and `dataset check --v2`.

v1 stays exactly as frozen: its labels, logs, manifest and SPLITS.json are read, never written,
and the build refuses to start if v1's own check finds any change. v2 is:

- every v1 session v1 put in train or validation (volunteers and generator copies included);
- every kept B2 session (data/b2), in its run's window, cleaned by v1's own rules;
- **no v1 test session**: they were used once, for v1's frozen result. v2's test is B2's test
  window only (blind cards only: round-2 cards never go to test).

Round-2 cards (data/b2/r2_cards.txt, ids only; batch-b2.md §5) were written by an author who
could read the defence: any of their sessions in B2's test window is dropped
(`non_blind_card_in_test`), so v2's test holds blind cards only.

Checked before anything is written (v1's checks on B2, then three across both batches):
- one split per card over all of v1 (test included) and v2;
- no round-2 card in test (the list itself, not "first seen in B2": B1 ran only about a
  quarter of the blind cards, so most blind test cards are first seen in B2);
- in B2, each card's recorded runs pair up, attack with twin, in each window (a session
  dropped by cleaning is reported in `excluded_b2`). A test card whose runs don't pair up (a run
  that failed every time) has all its test sessions dropped (`unpaired_card_in_test`).

Written: data/splits_v2/manifest.jsonl, data/splits_v2/SPLITS.json, and the `split` of each
B2 label (in data/b2/labels). Prints and stores counts and ids only.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from simulation.dataset.build import (
    check_dataset,
    label_with_split,
    manifest_row,
    sha256,
    write_atomically,
)
from simulation.dataset.checks import dataset_problems
from simulation.dataset.cleaning import exclusion_reason
from simulation.dataset.sources import DATA, DatasetError, load_sessions, read_jsonl

DATASET_VERSION = "2"
SPLITS = ("train", "validation", "test")
NON_BLIND_REASON = "non_blind_card_in_test"
UNPAIRED_REASON = "unpaired_card_in_test"


def variant_counts(runs_file: Path) -> dict[tuple[str, str], Counter]:
    """(card id, window) -> how many attack and twin runs were recorded (run metadata only)."""
    counts: dict[tuple[str, str], Counter] = defaultdict(Counter)
    for run in read_jsonl(runs_file):
        card_id, variant = card_of(run["scenario_id"])
        if card_id:
            counts[(card_id, run["window"])][variant] += 1
    return counts


def unpaired_test_cards(runs_file: Path) -> set[str]:
    """Cards whose test-window runs don't pair up (a run that failed every time it was tried):
    all their test sessions are dropped, attack and twin alike, so the choice never depends on
    how a run turned out and v2's test keeps attack and twin even."""
    return {
        card_id
        for (card_id, window), count in variant_counts(runs_file).items()
        if window == "test" and count["attack"] != count["twin"]
    }


def card_key(card_id: str | None) -> str | None:
    """A card id as every list here spells it (upper case), or None for a non-card session."""
    return card_id.upper() if card_id else None


def non_blind_cards(data_dir: Path) -> set[str]:
    """Round 2's card ids (data/b2/r2_cards.txt): train or validation only, never test."""
    path = data_dir / "b2" / "r2_cards.txt"
    return (
        {c.upper() for c in path.read_text(encoding="utf-8").split()} if path.is_file() else set()
    )


def card_of(scenario_id: str) -> tuple[str | None, str | None]:
    """(card id, variant) of a card run's scenario `card.<id>.<attack|twin>`."""
    if not scenario_id.startswith("card."):
        return None, None
    _card, card_id, variant = scenario_id.split(".")
    return card_id.upper(), variant


def session_cards(runs_file: Path) -> dict[str, str]:
    """Each card run's sessions -> the card id (metadata from the run records only)."""
    return {
        session["session_id"]: card_of(run["scenario_id"])[0]
        for run in read_jsonl(runs_file)
        if run["scenario_id"].startswith("card.")
        for session in run["sessions"]
    }


def card_splits(runs_file: Path, membership: dict[str, str | None]) -> dict[str, set[str]]:
    """Each card's splits, from its runs' sessions as `membership` places them."""
    found: dict[str, set[str]] = defaultdict(set)
    for run in read_jsonl(runs_file):
        card_id, _variant = card_of(run["scenario_id"])
        for session in run["sessions"] if card_id else []:
            split = membership.get(session["session_id"])
            if split:
                found[card_id].add(split)
    return found


def cross_batch_problems(
    data_dir: Path, v1: dict[str, Any], b2: dict[str, str], non_blind: set[str] = frozenset()
) -> list[str]:
    """The three checks across both batches (module docstring); `b2`: kept sessions' splits."""
    problems = []
    v1_cards = card_splits(data_dir / "runs.jsonl", v1["membership"])
    b2_cards = card_splits(data_dir / "b2" / "runs.jsonl", b2)
    for card_id in sorted(v1_cards.keys() | b2_cards.keys()):
        together = v1_cards.get(card_id, set()) | b2_cards.get(card_id, set())
        if len(together) > 1:
            problems.append(f"{card_id}: in more than one split ({sorted(together)})")
        if card_id in non_blind and "test" in together:
            problems.append(f"{card_id}: a round-2 (non-blind) card is in test")
    # As recorded, per window: cleaning may drop a session, but each card's runs pair up; a test
    # card whose runs don't is dropped whole (`unpaired_test_cards`) and isn't checked here.
    dropped = unpaired_test_cards(data_dir / "b2" / "runs.jsonl")
    for (card_id, window), count in sorted(variant_counts(data_dir / "b2" / "runs.jsonl").items()):
        if count["attack"] != count["twin"] and not (window == "test" and card_id in dropped):
            problems.append(
                f"{card_id}: {count['attack']} attack runs, {count['twin']} twins in {window}"
            )
    return problems


def label_facts(path: Path) -> tuple[str, bool]:
    label = json.loads(path.read_text(encoding="utf-8"))
    return label["actor_class"], bool(label["is_fraud"])


def v1_label_path(data_dir: Path, session_id: str, generated: bool) -> Path:
    return (data_dir / "generated" if generated else data_dir) / "labels" / f"{session_id}.json"


def build_v2(data_dir: Path = DATA, freeze: bool = False) -> dict[str, Any]:
    """Build (and optionally freeze) dataset v2; returns its SPLITS.json summary."""
    if changed := check_dataset(data_dir):
        raise DatasetError(f"v1 changed since its build, nothing written: {changed[0]}")
    v1_summary_path = data_dir / "splits" / "SPLITS.json"
    v1 = json.loads(v1_summary_path.read_text(encoding="utf-8"))
    b2_dir = data_dir / "b2"
    sessions = load_sessions(b2_dir, runs_from=data_dir)
    non_blind = non_blind_cards(data_dir)
    unpaired = unpaired_test_cards(b2_dir / "runs.jsonl")

    def test_drop(card_id: str | None) -> str | None:
        if card_key(card_id) in non_blind:
            return NON_BLIND_REASON
        return UNPAIRED_REASON if card_key(card_id) in unpaired else None

    reasons = {
        s.session_id: exclusion_reason(s) or (test_drop(s.card_id) if s.window == "test" else None)
        for s in sessions
    }
    kept = [s for s in sessions if reasons[s.session_id] is None]
    b2_splits = {s.session_id: str(s.window) for s in kept}
    problems = dataset_problems(kept, b2_splits)
    problems += cross_batch_problems(data_dir, v1, b2_splits, non_blind)
    if overlap := set(v1["membership"]) & {s.session_id for s in sessions}:
        problems.append(f"{sorted(overlap)[0]}: a session in both batches")
    if problems:
        listed = "\n  ".join(problems)  # ids and counts only
        raise DatasetError(f"{len(problems)} problems, nothing written:\n  {listed}")

    v1_kept = {sid: sp for sid, sp in v1["membership"].items() if sp in ("train", "validation")}
    membership = dict(sorted({**v1_kept, **b2_splits}.items()))
    out = data_dir / "splits_v2"
    before = out / "SPLITS.json"
    previous = json.loads(before.read_text(encoding="utf-8")) if before.is_file() else {}
    if previous.get("frozen"):
        if previous["membership"] != membership:
            raise DatasetError("v2 is frozen: who is in which split can no longer change")
        if changed := check_v2(data_dir):
            raise DatasetError(f"v2 is frozen and {len(changed)} files changed: {changed[0]}")

    for session in sessions:  # B2's labels only; v1's are never written
        data = label_with_split(session.label_path, b2_splits.get(session.session_id))
        if session.label_path.read_bytes() != data:
            session.label_path.write_bytes(data)
    v1_rows = read_jsonl(data_dir / "splits" / "manifest.jsonl")
    v1_cards = session_cards(data_dir / "runs.jsonl")  # so training groups a card's runs together
    rows = [
        r | {"batch": "B1", "card_id": v1_cards.get(r["session_id"])}
        for r in v1_rows
        if r["session_id"] in v1_kept
    ]
    rows += [
        manifest_row(s, b2_splits.get(s.session_id), reasons[s.session_id], {})
        | {"batch": "B2", "card_id": card_key(s.card_id)}
        for s in sessions
    ]
    write_atomically(out / "manifest.jsonl", "".join(json.dumps(r) + "\n" for r in rows))

    generated = {sid for sid, h in v1["files"].items() if h.get("generated")}
    cards = session_cards(data_dir / "runs.jsonl") | session_cards(b2_dir / "runs.jsonl")
    table: dict[str, Counter] = {split: Counter() for split in SPLITS}
    agent_fraud: dict[str, Counter] = {split: Counter() for split in SPLITS}
    for sid, split in membership.items():
        if sid in b2_splits:
            path, batch = b2_dir / "labels" / f"{sid}.json", "B2"
        else:
            path, batch = v1_label_path(data_dir, sid, sid in generated), "B1"
        actor, fraud = label_facts(path)
        table[split][f"{actor} {'fraud' if fraud else 'legitimate'}"] += 1
        if fraud and actor == "llm_agent":
            kind = "card attack" if sid in cards else "other agent"
            agent_fraud[split][f"{batch} {kind}"] += 1
    summary = {
        "manifest_sha256": sha256(out / "manifest.jsonl"),
        "dataset_version": DATASET_VERSION,
        "frozen": freeze or bool(previous.get("frozen")),
        "v1_splits_sha256": sha256(v1_summary_path),
        "counts": {split: dict(sorted(c.items())) for split, c in table.items()},
        "agent_fraud": {split: dict(sorted(c.items())) for split, c in agent_fraud.items()},
        "excluded_b2": dict(sorted(Counter(r for r in reasons.values() if r).items())),
        "membership": membership,
        "files": {
            s.session_id: {"log": sha256(s.log_path), "label": sha256(s.label_path)}
            for s in sessions
        },
    }
    write_atomically(before, json.dumps(summary, indent=1) + "\n")
    return summary


def check_v2(data_dir: Path = DATA) -> list[str]:
    """Every change since v2's build: v1's own check, v1's summary, and each B2 file."""
    path = data_dir / "splits_v2" / "SPLITS.json"
    if not path.is_file():
        return ["no data/splits_v2/SPLITS.json: run `kya.py dataset build --v2` first"]
    summary = json.loads(path.read_text(encoding="utf-8"))
    problems = check_dataset(data_dir)
    if sha256(data_dir / "splits" / "SPLITS.json") != summary["v1_splits_sha256"]:
        problems.append("data/splits/SPLITS.json (v1) changed after v2's build")
    if sha256(data_dir / "splits_v2" / "manifest.jsonl") != summary["manifest_sha256"]:
        problems.append("data/splits_v2/manifest.jsonl changed after the build")
    b2 = data_dir / "b2"
    for session_id, hashes in summary["files"].items():
        for kind, folder, suffix in (("log", "raw", ".jsonl"), ("label", "labels", ".json")):
            file = b2 / folder / f"{session_id}{suffix}"
            if not file.is_file() or sha256(file) != hashes[kind]:
                problems.append(f"{session_id}: its {kind} changed after the build")
    on_disk = {p.stem for p in (b2 / "labels").glob("S-*.json")}
    for session_id in sorted(on_disk - summary["files"].keys()):
        problems.append(f"{session_id}: in data/b2 but not in v2 (added after the build)")
    return problems
