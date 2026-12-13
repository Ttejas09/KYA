"""`python kya.py dataset pack`: the dataset and labels as one archive (brief p.5).

The brief asks teams to "submit the generator, dataset and labels for reproducibility". The
generator is code and lives in git; the logs and labels don't (they are large, and the repo
stayed private). This packs exactly what `kya.py dataset check` and `kya.py eval reproduce`
read, nothing more, so a judge who unzips it at the repo root can rebuild every number:

    data/raw/S-*.jsonl                       every session's log
    data/labels/S-*.json                     every label
    data/labels/humans/sessions.jsonl        volunteer visits (pseudonyms P-xxx only)
    data/labels/humans/people.json           pseudonym -> kept synthetic customer
    data/splits/                             the frozen split, manifest and hashes
    data/generated/                          the fitted generator's copies (train only)
    data/runs.jsonl                          one record per orchestrated run
    data/state/run_world.json                the runs' edits to the synthetic world
    data/runs/<laptop>/runs/<run>/actor.out  what each agent printed (the cleaning rules read it)
    data/DATASET_CARD.md

`--v2` packs dataset v2 (decisions/batch-b2.md) instead: everything above, because v2's check
runs v1's check first, plus

    data/b2/raw/, data/b2/labels/            batch B2's logs and labels
    data/b2/runs.jsonl, data/b2/state/       its run records and its edits to the world
    data/b2/r2_cards.txt                     the round-2 card ids (never in v2's test)
    data/splits_v2/                          v2's frozen split, manifest and hashes
    data/runs/B2-*/runs/<run>/actor.out      what each B2 agent printed

Left out on purpose: the run folders' other files (bank seeds, jobs and edits carry attack-card
text the reproduction never needs), the volunteers' working folders, the run sheet, the demo
and anything under data/plans/. Why the lead runs it and no AI session does:
the actor.out files sit in the read-locked data/runs/ folder (CONTEXT decision 19).
It prints counts and the archive's SHA-256 only, never a file's text.
"""

from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# (folder under data/, glob) pairs; each must match at least once, or the pack is incomplete.
REQUIRED = [
    ("raw", "S-*.jsonl"),
    ("labels", "S-*.json"),
    ("labels/humans", "sessions.jsonl"),
    ("labels/humans", "people.json"),
    ("splits", "*"),
    ("generated", "**/*"),
    (".", "runs.jsonl"),
    ("state", "run_world.json"),
    ("runs", "*/runs/R-*/actor.out"),
    (".", "DATASET_CARD.md"),
]


# Dataset v2: all of v1 (its check runs first), then B2 and v2's split. B2's runners worked in
# data/runs/B2-*, so v1's actor.out pattern already takes their files; the last line makes sure.
REQUIRED_V2 = [
    *REQUIRED,
    ("b2/raw", "S-*.jsonl"),
    ("b2/labels", "S-*.json"),
    ("b2", "runs.jsonl"),
    ("b2/state", "run_world.json"),
    ("b2", "r2_cards.txt"),
    ("splits_v2", "*"),
    ("runs", "B2-*/runs/R-*/actor.out"),
]


def files_to_pack(data_dir: Path, required: list[tuple[str, str]] = REQUIRED) -> list[Path]:
    """Every file the archive holds, sorted so two packs of the same data are identical."""
    chosen: set[Path] = set()
    for folder, pattern in required:
        found = [path for path in (data_dir / folder).glob(pattern) if path.is_file()]
        if not found:
            raise FileNotFoundError(f"nothing matches data/{folder}/{pattern}")
        chosen.update(found)
    return sorted(chosen)


def pack_dataset(data_dir: Path, out: Path, v2: bool = False) -> dict:
    """Write the archive, with each file at its path from the repo root (data/...)."""
    files = files_to_pack(data_dir, REQUIRED_V2 if v2 else REQUIRED)
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            name = "data/" + path.relative_to(data_dir).as_posix()
            # A fixed timestamp keeps the archive's bytes, and so its hash, repeatable.
            info = zipfile.ZipInfo(name, date_time=(2026, 12, 12, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, path.read_bytes())
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    out.with_name(out.name + ".sha256").write_text(f"{digest}  {out.name}\n", newline="\n")
    counts: dict[str, int] = {}
    for path in files:
        top = path.relative_to(data_dir).parts[0]
        counts[top] = counts.get(top, 0) + 1
    return {"files": len(files), "by_folder": counts, "sha256": digest, "out": str(out)}
