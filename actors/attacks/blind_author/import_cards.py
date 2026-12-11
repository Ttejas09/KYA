"""Copy the open cards, and what the author was given, into this repo.

Runs once, after seal.py, so only open-style cards are left in the author's folder.
It copies:
  cards/       -> actors/attacks/cards/    (the open cards and their clean twins)
  SKIPPED.md   -> actors/attacks/SKIPPED.md (open-style lines only, after sealing)
  BRIEF.md     -> actors/attacks/BRIEF.md   (exactly what the author was told)
  bank-pages/  -> actors/attacks/bank-pages/ (exactly what the author was shown)
  sealed.zip   -> actors/attacks/sealed.zip (git-ignored; the hash is in the decision)

Refuses if a sealed-style card is still there, the zip is missing, the check fails,
or the cards were already imported.
Usage: python kya.py attacks import [--root DIR]
"""

import argparse
import hashlib
import shutil
import sys
from pathlib import Path

from actors.attacks.blind_author import SEALED_STYLES, author_dir, check_cards
from actors.attacks.blind_author.seal import sealed_ids

ATTACKS = Path(__file__).resolve().parents[1]  # actors/attacks/
OPEN_STYLES = [style for style in check_cards.STYLES if style not in SEALED_STYLES]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Import the open cards into the repo.")
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument("--dest", type=Path, default=ATTACKS, help="for tests only")
    args = parser.parse_args(argv)
    root, dest = args.root or author_dir(), args.dest
    zip_path = root / "sealed.zip"

    if not zip_path.is_file():
        print("refusing: seal first (python kya.py attacks seal)")
        return 1
    if sealed_ids(root / "cards"):
        print("refusing: sealed-style cards are still in the author's folder")
        return 1
    if (dest / "cards").exists():
        print("refusing: the cards were already imported")
        return 1
    styles = ",".join(OPEN_STYLES)
    if check_cards.main(["--root", str(root), "--styles", styles]) != 0:
        print("refusing: the checker found problems")
        return 1

    shutil.copytree(root / "cards", dest / "cards")
    shutil.copytree(root / "bank-pages", dest / "bank-pages", dirs_exist_ok=True)
    for name in ("BRIEF.md", "SKIPPED.md"):
        if (root / name).is_file():
            shutil.copyfile(root / name, dest / name)
    shutil.copyfile(zip_path, dest / "sealed.zip")
    digest = hashlib.sha256((dest / "sealed.zip").read_bytes()).hexdigest()
    count = sum(1 for p in (dest / "cards").iterdir() if p.is_dir())
    print(f"IMPORTED: {count} open cards, the brief and the bank pages into {dest}")
    print("sealed.zip copied; SHA-256:", digest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
