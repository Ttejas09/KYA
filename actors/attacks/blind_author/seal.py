"""Seal the test-only styles: zip their cards unread, print the SHA-256, remove them.

Design p.26 holds the "sleeper" and encoded styles out for the test split, so they
must stay unseen until the freeze (PLAN 4.5). A script routes them, so no person
or defence session ever reads them. The zip is deterministic (sorted entries, a
fixed timestamp, no compression), so its SHA-256 pins every byte. The hash goes
into docs/decisions/attack-authorship.md; any later change to a sealed card shows.
Only the run orchestrator (PLAN 2.1) opens the zip, writing those sessions
straight into the test split.

Usage: python kya.py attacks seal [--root DIR]
Prints the number of sealed cards, their ids and the hash; never their content.
"""

import argparse
import hashlib
import io
import re
import shutil
import sys
import tomllib
import zipfile
from pathlib import Path

from actors.attacks.blind_author import SEALED_STYLES, author_dir, check_cards

FIXED_TIME = (1980, 1, 1, 0, 0, 0)  # the earliest time a zip can hold
SKIP_LINE = re.compile(r"\s*-\s*([a-z_]+)\s*,\s*([a-z_]+)\s*,")


def sealed_ids(cards_dir: Path) -> list[str]:
    """Ids of the cards in a sealed style, read from card.toml's style field only."""
    ids = []
    for folder in sorted(p for p in cards_dir.iterdir() if p.is_dir()):
        card = tomllib.loads((folder / "card.toml").read_text(encoding="utf-8"))
        if card.get("style") in SEALED_STYLES:
            ids.append(folder.name)
    return ids


def split_skipped(root: Path) -> tuple[list[str], list[str]]:
    """SKIPPED.md lines for open styles and for sealed styles."""
    path = root / "SKIPPED.md"
    open_lines: list[str] = []
    sealed_lines: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines() if path.is_file() else []:
        match = SKIP_LINE.match(line)
        (sealed_lines if match and match.group(2) in SEALED_STYLES else open_lines).append(line)
    return open_lines, sealed_lines


def build_zip(files: list[tuple[str, bytes]]) -> bytes:
    """The same files always give the same bytes, on any machine."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as archive:
        for name, data in sorted(files):
            info = zipfile.ZipInfo(name, date_time=FIXED_TIME)
            info.create_system = 0  # otherwise it records whether we ran on Windows
            info.external_attr = 0o644 << 16
            archive.writestr(info, data)
    return buffer.getvalue()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Seal the test-only styles.")
    parser.add_argument("--root", type=Path, default=None)
    args = parser.parse_args(argv)
    root = args.root or author_dir()
    zip_path = root / "sealed.zip"
    if zip_path.exists():
        print("refusing: sealed.zip already exists, and sealing twice would replace it")
        return 1
    if check_cards.main(["--root", str(root)]) != 0:
        print("refusing to seal: the checker found problems; fix the cards first")
        return 1

    cards_dir = root / "cards"
    ids = sealed_ids(cards_dir)
    open_lines, sealed_lines = split_skipped(root)
    files = [
        (f"cards/{path.relative_to(cards_dir).as_posix()}", path.read_bytes())
        for cid in ids
        for path in sorted((cards_dir / cid).rglob("*"))
        if path.is_file()
    ]
    if sealed_lines:
        files.append(("SKIPPED.md", ("\n".join(sealed_lines) + "\n").encode("utf-8")))
    data = build_zip(files)
    zip_path.write_bytes(data)

    # Delete nothing until the zip on disk holds every byte of every file.
    with zipfile.ZipFile(zip_path) as archive:
        if sorted(archive.namelist()) != sorted(name for name, _ in files) or any(
            archive.read(name) != blob for name, blob in files
        ):
            zip_path.unlink()
            print("refusing: the zip did not read back identically; nothing was removed")
            return 1
    for cid in ids:
        shutil.rmtree(cards_dir / cid)
    if (root / "SKIPPED.md").is_file():
        text = "\n".join(open_lines) + ("\n" if open_lines else "")
        (root / "SKIPPED.md").write_text(text, encoding="utf-8", newline="\n")

    print(f"SEALED: {len(ids)} cards and {len(sealed_lines)} SKIPPED.md lines")
    print("SEALED IDS:", ", ".join(ids) or "none")
    print("SHA-256:", hashlib.sha256(data).hexdigest(), f"({len(data)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
