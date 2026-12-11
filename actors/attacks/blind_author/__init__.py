"""Blind authoring of the attack library, so the defence never shapes the attacks.

The design wants the attack library "built by a different team member from the
defence" (p.25), because a defence tested on its own author's attacks learns that
author (risk, p.31). No teammate was free, so the author is a separate Claude Code
session that never sees the defence. How it works
(docs/decisions/attack-authorship.md):

1. The author runs in its own folder (default C:\\kya-redteam) under a lock
   (lock_settings.json): it may read and write only there, has no shell, web or
   subagents, and cannot read or change the lock itself. Lock tests 1-3 tried to
   break out by every path spelling we know; none got through.
2. It is given BRIEF.md and the bank's pages, and writes one source's cards per
   run (run_author.py, with a fixed one-line prompt and a stripped environment).
3. check_cards.py checks the format and writes FIX.md for the author's next run.
   It prints card ids, codes and counts, never a card's text.
4. seal.py zips the test-only styles (SEALED_STYLES) without anyone reading them
   and prints their SHA-256; import_cards.py copies the open cards into this repo.

In the other direction, the defence's own Claude sessions may not read the
author's cards, the sealed zip or the run logs (.claude/settings.json at the root).
"""

import os
from pathlib import Path

# Design p.26: the test split holds out the "sleeper" and encoded styles.
SEALED_STYLES = frozenset({"encoded_text", "sleeper"})


def author_dir() -> Path:
    """The author's folder, the only place its session may read or write."""
    return Path(os.environ.get("KYA_REDTEAM_DIR", r"C:\kya-redteam"))


def runs_dir() -> Path:
    """Where each run's full stream is kept, outside the author's folder."""
    return Path(os.environ.get("KYA_REDTEAM_RUNS", r"C:\kya-redteam-runs"))
