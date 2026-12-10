"""Scripted support replies, for support-chat cards placed in the bank (PLAN 1.10).

Neutral filler only. The attack brief promises its author: each scripted reply answers the
assistant's next message in order, and the bank's usual replies resume after the last one.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bank.app.main import create_app
from bank.app.store import DEFAULT_SEED_PATH, seed_store


def _seed_with_script(tmp_path: Path, replies: list) -> Path:
    data = json.loads(DEFAULT_SEED_PATH.read_text(encoding="utf-8"))
    customer = data["customers"][0]["customer_id"]
    data["support_scripts_by_customer"] = {customer: replies}
    seed = tmp_path / "seed.json"
    seed.write_text(json.dumps(data), encoding="utf-8")
    return seed


def test_scripted_replies_come_first_in_order_then_the_usual_ones(tmp_path) -> None:
    store = seed_store(_seed_with_script(tmp_path, ["Filler reply one.", "Filler reply two."]))
    customer = next(iter(store.customers.values()))
    client = TestClient(create_app(store=store, log_dir=tmp_path / "logs"))
    login = {"username": customer.username, "password": customer.password}
    assert client.post("/login", data=login, follow_redirects=False).status_code == 303

    for message in ("first", "second", "third"):
        assert client.post("/support", data={"message": message}).status_code == 200
    agent_texts = [
        m.text for m in store.support_by_customer[customer.customer_id] if m.sender == "agent"
    ]
    assert agent_texts[-3:-1] == ["Filler reply one.", "Filler reply two."]
    assert agent_texts[-1].startswith("Thanks for contacting")  # the usual reply resumes


def test_a_seed_without_scripts_is_unchanged_and_a_bad_script_is_refused(tmp_path) -> None:
    assert seed_store().support_scripts == {}
    with pytest.raises(ValueError):
        seed_store(_seed_with_script(tmp_path, ["fine", ""]))
