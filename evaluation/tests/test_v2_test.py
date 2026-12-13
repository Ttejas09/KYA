"""v2's test read opens only once, and only after v2 is frozen (evaluation/v2_test.py)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from evaluation import v2_test


def test_v2_test_refuses_before_the_freeze(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="once, after"):
        v2_test.evaluate_v2_test(tmp_path)
    (tmp_path / "splits_v2").mkdir()
    (tmp_path / "splits_v2" / "SPLITS.json").write_text(json.dumps({"frozen": False}), "utf-8")
    with pytest.raises(RuntimeError, match="once, after"):
        v2_test.evaluate_v2_test(tmp_path)


def test_v2_test_refuses_a_second_read(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "splits_v2").mkdir()
    (tmp_path / "splits_v2" / "SPLITS.json").write_text(json.dumps({"frozen": True}), "utf-8")
    done = tmp_path / "test.json"
    done.write_text("{}", "utf-8")
    monkeypatch.setattr(v2_test, "OUT", done)
    monkeypatch.setattr(v2_test, "ROOT", tmp_path)
    with pytest.raises(RuntimeError, match="read already"):
        v2_test.evaluate_v2_test(tmp_path)
