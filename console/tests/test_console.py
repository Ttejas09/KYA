"""The analyst console reads the scorer's feed and the replays, and serves the page."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from console.app import create_app


def record(session: str, action: str, score: int) -> dict:
    decision = {"agent_class": "llm_agent", "agent_trust_score": score, "action": action}
    return {"session_id": session, "decided_at_ms": 1, "decision": decision, "trust_line": []}


def test_live_decisions_come_newest_first_then_replays(tmp_path):
    feed = tmp_path / "feed.jsonl"
    lines = [json.dumps(record("S-1", "allow", 80)), json.dumps(record("S-2", "block", 20))]
    feed.write_text("\n".join(lines) + "\n{half a line", "utf-8")  # a line being written
    replays = tmp_path / "replays"
    replays.mkdir()
    (replays / "G03.json").write_text(json.dumps({**record("G-3", "block", 45), "title": "G03"}))
    client = TestClient(create_app(feed, replays))
    listed = client.get("/api/sessions").json()
    assert [s["session_id"] for s in listed] == ["S-2", "S-1", "G-3"]
    assert [s["kind"] for s in listed] == ["live", "live", "replay"]
    assert client.get(f"/api/session/{listed[0]['key']}").json()["decision"]["action"] == "block"
    assert client.get("/api/session/nope").status_code == 404
    assert "KYA analyst console" in client.get("/").text


def test_no_feed_yet_is_an_empty_live_list(tmp_path):
    client = TestClient(create_app(tmp_path / "missing.jsonl", tmp_path))
    assert client.get("/api/sessions").json() == []
