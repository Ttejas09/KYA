"""Settings for every area's tests.

Tests must never write into data/raw/, which holds the real dataset: a test session mixed into
the training data would be a silent label leak. So every bank a test starts, in this process or
as a subprocess (which inherits the environment), logs to a temporary folder instead.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest


@pytest.fixture(scope="session", autouse=True)
def bank_logs_go_to_a_temporary_folder(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    folder = tmp_path_factory.mktemp("bank-logs")
    previous = os.environ.get("KYA_LOG_DIR")
    os.environ["KYA_LOG_DIR"] = str(folder)
    yield folder
    if previous is None:
        os.environ.pop("KYA_LOG_DIR", None)
    else:
        os.environ["KYA_LOG_DIR"] = previous


@pytest.fixture(scope="session", autouse=True)
def the_scorer_journals_to_a_temporary_file(
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[Path]:
    """Likewise the scorer's journal (data/state/journal.jsonl): a test's /observe must never
    become part of the real store's memory."""
    folder = tmp_path_factory.mktemp("scorer")
    names = {"KYA_JOURNAL": "journal.jsonl", "KYA_AUDIT": "audit.jsonl"}  # and the audit log
    previous = {name: os.environ.get(name) for name in names}
    for name, file in names.items():
        os.environ[name] = str(folder / file)
    yield folder / "journal.jsonl"
    for name, value in previous.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value
