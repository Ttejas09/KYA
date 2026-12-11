"""The bank's registry seed file stays in step with the roster (PLAN 1.9).

data/state/agent_registry.json is committed, so the bank starts with it (bank/app/main.py). It is
generated from simulation/registry/roster.py and must never drift from it: a bank checking
signatures against an old roster would call a newly registered agent unknown.
"""

from __future__ import annotations

from common.agent_registry import REGISTRY_FILE, read_registry
from simulation.registry.roster import registry_file_text


def test_the_committed_seed_file_matches_the_roster() -> None:
    # Compared as text with LF line ends: git may check the file out with CRLF on Windows.
    committed = REGISTRY_FILE.read_bytes().decode("utf-8").replace("\r\n", "\n")
    assert committed == registry_file_text(), "stale: run `python kya.py registry write`"


def test_the_bank_would_load_it() -> None:
    read_registry(REGISTRY_FILE)  # raises if the file is broken in any way
