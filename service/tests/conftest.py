"""Fixtures for the service tests: the world's seed writes, made once, and a fresh service each.

A store only moves forward in time, so every test gets its own service, journal and audit log;
none of them touches data/state/.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from jobs.state_seed import world_writes
from service.app import ROOT, create_app

STATE_DIR = ROOT / "data" / "state"


@pytest.fixture(scope="session")
def seed():
    return world_writes(STATE_DIR)


@pytest.fixture
def client(seed, tmp_path):
    return TestClient(
        create_app(
            STATE_DIR, journal=tmp_path / "journal.jsonl", seed=seed, audit=tmp_path / "audit.jsonl"
        ),
        raise_server_exceptions=False,
    )
