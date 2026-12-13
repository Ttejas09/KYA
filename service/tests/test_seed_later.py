"""KYA_SEED_LATER hands the scorer extra world edits (the live demo's attack-card set-ups)."""

from __future__ import annotations

import os

import service.app as service_app


def test_seed_later_folders_reach_the_seed(monkeypatch, tmp_path):
    seen = {}

    def fake_world_writes(state_dir, data_dir=None, later=()):
        seen["later"] = later
        return []

    monkeypatch.setattr(service_app, "world_writes", fake_world_writes)
    monkeypatch.setenv(
        "KYA_SEED_LATER", os.pathsep.join([str(tmp_path / "a"), str(tmp_path / "b")])
    )
    service_app.build_store(tmp_path, None)
    assert seen["later"] == (tmp_path / "a", tmp_path / "b")


def test_without_it_nothing_is_added(monkeypatch, tmp_path):
    seen = {}
    monkeypatch.setattr(
        service_app,
        "world_writes",
        lambda s, data_dir=None, later=(): seen.update(later=later) or [],
    )
    monkeypatch.delenv("KYA_SEED_LATER", raising=False)
    service_app.build_store(tmp_path, None)
    assert seen["later"] == ()
