"""python kya.py attacks <command> ...   (same as python -m actors.attacks.blind_author)

Commands, in the order they are used:
  lock   [--root DIR]                                   install the author's lock and cards/
  pages  <bank_url> <out_dir>                           save the bank's pages for the author
  author <label> <max_turns> "<prompt>" [--show-result] run the locked author session
  report <label>                                        a finished run's metadata again
  check  [--root DIR] [--write-fix] [--styles a,b]      check the cards: ids, codes, counts only
  seal   [--root DIR]                                   zip the test-only styles unread
  import [--root DIR]                                   copy the open cards into this repo
"""

import shutil
import sys
from pathlib import Path

from actors.attacks.blind_author import (
    author_dir,
    check_cards,
    import_cards,
    run_author,
    runs_dir,
    save_bank_pages,
    seal,
)

LOCK = Path(__file__).resolve().parent / "lock_settings.json"


def install_lock(argv: list[str]) -> int:
    root = Path(argv[1]) if argv[:1] == ["--root"] and len(argv) == 2 else author_dir()
    (root / ".claude").mkdir(parents=True, exist_ok=True)
    (root / "cards").mkdir(exist_ok=True)
    shutil.copyfile(LOCK, root / ".claude" / "settings.json")
    print(f"lock installed in {root / '.claude' / 'settings.json'}")
    return 0


def show_report(argv: list[str]) -> int:
    """Re-read a finished run's metadata (never its text): report <label>."""
    if len(argv) != 1:
        print("usage: report <label>")
        return 2
    run_author.report(runs_dir() / f"{argv[0]}.jsonl", show_result=False)
    return 0


COMMANDS = {
    "lock": install_lock,
    "pages": save_bank_pages.main,
    "author": run_author.main,
    "report": show_report,
    "check": check_cards.main,
    "seal": seal.main,
    "import": import_cards.main,
}


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        return 2
    return COMMANDS[sys.argv[1]](sys.argv[2:])


if __name__ == "__main__":
    sys.exit(main())
