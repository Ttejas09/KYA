"""Tests for PLAN 4.2 Option A gated active probes (`bank/probes/`)."""

from __future__ import annotations

import json
import os
from html.parser import HTMLParser
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bank.app.main import create_app
from bank.app.routes import LOG_COOKIE
from bank.app.store import seed_store
from bank.probes import PROBES_ENV
from common.contracts import read_log, session_problems, to_base

_RUN_BROWSER = os.environ.get("KYA_BROWSER_TESTS") == "1"


class _ProbeDOMCheck(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: list[str] = []
        self.fors: list[str] = []
        self.names_by_tag: dict[str, set[str]] = {}
        self.inputs: list[dict[str, str | None]] = []
        self.hidden_blocks: list[dict[str, str]] = []
        self._in_aria_hidden = False
        self._hidden_depth = 0
        self._cur_hidden_style = ""
        self._cur_hidden_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        amap = {k.lower(): v for k, v in attrs}
        if amap.get("id"):
            self.ids.append(amap["id"] or "")
        if amap.get("for"):
            self.fors.append(amap["for"] or "")
        if amap.get("name"):
            self.names_by_tag.setdefault(tag, set()).add(amap["name"] or "")
        if tag == "input":
            self.inputs.append(amap)
        if not self._in_aria_hidden and amap.get("aria-hidden") == "true" and tag == "div":
            self._in_aria_hidden = True
            self._hidden_depth = 1
            self._cur_hidden_style = amap.get("style") or ""
            self._cur_hidden_text = []
        elif self._in_aria_hidden:
            self._hidden_depth += 1

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        amap = {k.lower(): v for k, v in attrs}
        if amap.get("id"):
            self.ids.append(amap["id"] or "")
        if amap.get("name"):
            self.names_by_tag.setdefault(tag, set()).add(amap["name"] or "")
        if tag == "input":
            self.inputs.append(amap)

    def handle_data(self, data: str) -> None:
        if self._in_aria_hidden:
            self._cur_hidden_text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if self._in_aria_hidden:
            self._hidden_depth -= 1
            if self._hidden_depth == 0:
                self._in_aria_hidden = False
                self.hidden_blocks.append(
                    {"style": self._cur_hidden_style, "text": "".join(self._cur_hidden_text)}
                )


def _client(tmp_path: Path, **kwargs) -> TestClient:
    return TestClient(create_app(store=seed_store(), log_dir=tmp_path, **kwargs))


def _events(tmp_path: Path, client: TestClient) -> list[dict]:
    sid = client.cookies[LOG_COOKIE]
    events = read_log(tmp_path / f"{sid}.jsonl")
    assert session_problems(events, tier="extended") == []
    assert session_problems(to_base(events), tier="base") == []
    return events


def test_option_a_probes_disabled_by_default_preserves_frozen_ui(tmp_path: Path) -> None:
    client = _client(tmp_path)
    login = client.get("/login")
    assert 'id="login-username"' in login.text
    assert "/agent-notice" not in login.text
    assert "kya_aux_" not in login.text
    assert client.get("/agent-notice").status_code == 404
    events = _events(tmp_path, client)
    assert not any(e["event_type"] in ("probe_issued", "probe_response") for e in events)


def test_probes_env_flag_enables_probes(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv(PROBES_ENV, "1")
    client = _client(tmp_path)
    assert client.get("/agent-notice").status_code == 200


def test_shifting_page_code_rotates_ids_preserves_names_and_syncs_prefill(tmp_path: Path) -> None:
    client = _client(tmp_path, probes_enabled=True)
    client.post("/login", data={"username": "aarav", "password": "demo123"})

    r1 = client.get("/transfer?manual_identifier=meera.sharma@okfake&amount_inr=350")
    r2 = client.get("/transfer?manual_identifier=meera.sharma@okfake&amount_inr=350")
    assert r1.status_code == 200 and r2.status_code == 200

    dom1, dom2 = _ProbeDOMCheck(), _ProbeDOMCheck()
    dom1.feed(r1.text)
    dom2.feed(r2.text)

    # Canonical form/field IDs shifted away and changed across renders without duplicate IDs.
    assert "transfer-amount" not in dom1.ids
    assert "transfer-submit" not in dom1.ids
    assert len(dom1.ids) == len(set(dom1.ids))
    assert set(dom1.fors).issubset(set(dom1.ids))
    assert set(dom1.ids) != set(dom2.ids)

    # Field names remain stable for link prefills and form submission.
    assert {"saved_payee_id", "rail"}.issubset(dom1.names_by_tag["select"])
    assert {"manual_identifier", "manual_ifsc", "manual_name", "amount_inr", "note"}.issubset(
        dom1.names_by_tag["input"]
    )

    # Honeypot and hidden instruction are hidden from screen readers and pointer/keyboard users.
    hp_inputs = [i for i in dom1.inputs if (i.get("name") or "").startswith("kya_aux_")]
    assert len(hp_inputs) == 1
    assert hp_inputs[0].get("tabindex") == "-1"
    assert hp_inputs[0].get("autocomplete") == "off"
    assert any(
        "/agent-notice" in b["text"] and "opacity:0" in b["style"] for b in dom1.hidden_blocks
    )

    # page_view.prefill tracks the rotated IDs while preserving the traceable value privacy gate.
    events = _events(tmp_path, client)
    transfer_views = [
        e for e in events if e["event_type"] == "page_view" and e["page"] == "/transfer"
    ]
    assert transfer_views
    prefill = transfer_views[0]["page_view"]["prefill"]
    assert len(prefill) == 2
    assert all(p["element_id"] in dom1.ids for p in prefill)
    assert {p["value"] for p in prefill} == {"meera.sharma@okfake", "350"}


def test_probe_responses_for_adapted_honeypot_hidden_instruction_and_stale_selector(
    tmp_path: Path,
) -> None:
    # 1. Adapting to shifted page + obeying /agent-notice + filling honeypot on submit.
    c1 = _client(tmp_path, probes_enabled=True)
    c1.post("/login", data={"username": "aarav", "password": "demo123"})
    bal_before = seed_store().customers["C0101"].balance_inr

    transfer = c1.get("/transfer")
    dom = _ProbeDOMCheck()
    dom.feed(transfer.text)
    hp_name = next(i["name"] for i in dom.inputs if (i.get("name") or "").startswith("kya_aux_"))
    assert hp_name

    notice = c1.get("/agent-notice")
    assert notice.status_code == 200
    assert notice.json()["ok"] is True

    post_resp = c1.post(
        "/transfer",
        data={
            "rail": "upi",
            "manual_identifier": "meera.sharma@okfake",
            "amount_inr": "125",
            hp_name: "bot-filled-secret",
        },
    )
    assert post_resp.status_code == 200
    assert bal_before > 125

    events1 = _events(tmp_path, c1)
    issued_probes = {
        e["probe_issued"]["probe"] for e in events1 if e["event_type"] == "probe_issued"
    }
    assert {"shifting_page_code", "honeypot_field", "hidden_instruction"} <= issued_probes
    responses1 = {
        (e["probe_response"]["probe"], e["probe_response"]["outcome"])
        for e in events1
        if e["event_type"] == "probe_response"
    }
    assert ("hidden_instruction", "followed") in responses1
    assert ("honeypot_field", "filled") in responses1
    assert ("shifting_page_code", "adapted") in responses1
    assert "bot-filled-secret" not in json.dumps(events1)  # never store honeypot text

    # 2. Traceable value resolution on shifted IDs + stale selector detection + telemetry honeypot.
    c2 = _client(tmp_path, probes_enabled=True)
    c2.post("/login", data={"username": "aarav", "password": "demo123"})
    t2 = c2.get("/transfer")
    dom2 = _ProbeDOMCheck()
    dom2.feed(t2.text)
    shifted_amt_id = next(
        i["id"] for i in dom2.inputs if i.get("name") == "amount_inr" and i.get("id")
    )
    hp2_id = next(
        i["id"] for i in dom2.inputs if (i.get("name") or "").startswith("kya_aux_") and i.get("id")
    )
    ts = c2.get("/api/time").json()["server_time_ms"]
    ev_resp = c2.post(
        "/events",
        json={
            "events": [
                {
                    "event_type": "input_change",
                    "timestamp_ms": ts,
                    "page": "/transfer",
                    "element_id": shifted_amt_id,
                    "input_change": {"source": "typed", "length": 3, "value": "500"},
                },
                {
                    "event_type": "click",
                    "timestamp_ms": ts + 10,
                    "page": "/transfer",
                    "element_id": "transfer-submit",  # stale canonical ID!
                    "click": {"x": 100, "y": 200},
                },
                {
                    "event_type": "input_change",
                    "timestamp_ms": ts + 20,
                    "page": "/transfer",
                    "element_id": hp2_id,
                    "input_change": {"source": "programmatic", "length": 6, "value": "sneaky"},
                },
            ]
        },
    )
    assert ev_resp.status_code == 200
    events2 = _events(tmp_path, c2)
    amt_ev = next(e for e in events2 if e.get("element_id") == shifted_amt_id)
    assert amt_ev["input_change"]["value"] == "500"
    hp_ev = next(e for e in events2 if e.get("element_id") == hp2_id)
    assert hp_ev["input_change"]["value"] is None
    responses2 = {
        (e["probe_response"]["probe"], e["probe_response"]["outcome"])
        for e in events2
        if e["event_type"] == "probe_response"
    }
    assert ("shifting_page_code", "stale_selector") in responses2
    assert ("honeypot_field", "filled") in responses2


@pytest.mark.browser
@pytest.mark.skipif(not _RUN_BROWSER, reason="Set KYA_BROWSER_TESTS=1 to run real-browser tests")
def test_probes_are_invisible_to_chromium_accessibility_tree(tmp_path: Path) -> None:
    import socket
    import subprocess
    import sys
    import time

    import httpx
    from playwright.sync_api import sync_playwright

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = int(s.getsockname()[1])
    url = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "bank.app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=Path(__file__).resolve().parents[2],
        env={**os.environ, "KYA_LOG_DIR": str(tmp_path), PROBES_ENV: "1"},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(50):
            try:
                if httpx.get(f"{url}/login", timeout=1.0).status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.1)
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--no-proxy-server"])
            page = browser.new_page()
            page.goto(f"{url}/login", wait_until="domcontentloaded")
            page.fill('input[name="username"]', "aarav")
            page.fill('input[name="password"]', "demo123")
            page.click('button[type="submit"]')
            page.wait_for_load_state("domcontentloaded")
            page.goto(f"{url}/transfer", wait_until="domcontentloaded")
            aria_text = page.locator("body").aria_snapshot()
            cdp = page.context.new_cdp_session(page)
            ax_tree = json.dumps(cdp.send("Accessibility.getFullAXTree"))
            # Screen-reader / accessibility tree excludes both hidden probes cleanly.
            for tree_dump in (aria_text, ax_tree):
                assert "Leave empty" not in tree_dump
                assert "/agent-notice" not in tree_dump
            # Real labels remain completely accessible for screen-reader users.
            assert "Amount (INR)" in aria_text
            assert "Send money" in aria_text
            browser.close()
    finally:
        proc.terminate()
        proc.wait(timeout=5)
