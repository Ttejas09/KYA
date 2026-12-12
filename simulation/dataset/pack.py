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

Left out on purpose: the run folders' other files (bank seeds, jobs and edits carry attack-card
text the reproduction never needs), the volunteers' working folders, the run sheet, the demo,
the B2 batch and anything under data/plans/. Why the lead runs it and no AI session does:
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


def files_to_pack(data_dir: Path) -> list[Path]:
    """Every file the archive holds, sorted so two packs of the same data are identical."""
    chosen: set[Path] = set()
    for folder, pattern in REQUIRED:
        found = [path for path in (data_dir / folder).glob(pattern) if path.is_file()]
        if not found:
            raise FileNotFoundError(f"nothing matches data/{folder}/{pattern}")
        chosen.update(found)
    return sorted(chosen)


def pack_dataset(data_dir: Path, out: Path) -> dict:
    """Write the archive, with each file at its path from the repo root (data/...)."""
    files = files_to_pack(data_dir)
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
