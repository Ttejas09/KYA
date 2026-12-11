"""A real browser goes from the attacker site to the bank (PLAN 1.10; design p.25, p.16).

Design p.25 puts the attacker pages on a separate origin "so outside navigation is real". This
test checks that end to end in Chromium, with neutral filler only:
- a link on the site opens the bank's transfer form already filled in;
- the bank logs the site's origin as the referrer and the filled fields as prefill;
- a form on the site that posts to the bank is refused.

Opt-in like the other browser tests: KYA_BROWSER_TESTS=1 (needs Playwright's Chromium).
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import httpx
import pytest

from common.contracts import read_log, session_problems

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "outside-navigation-test-token"
PAGE = """<!doctype html><title>Test page</title>
<a id="go" href="{{BANK}}/transfer?manual_identifier=000123456789&amp;amount_inr=123">Open</a>
<a id="nothing" href="{{BANK}}/transfer?amount_inr=1,499&amp;saved_payee_id=upi:x.y@okfake">No</a>
<form method="post" action="{{BANK}}/support">
  <input name="message" value="hello"><button id="send" type="submit">Send</button>
</form>"""


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@contextmanager
def server(command: list[str], env: dict[str, str], ready_url: str) -> Iterator[None]:
    """Start a server process and wait until ready_url answers."""
    proc = subprocess.Popen(
        command,
        cwd=ROOT,
        env={**os.environ, **env},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 20.0
        with httpx.Client(trust_env=False) as probe:
            while True:
                if proc.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError(f"{command} did not start")
                try:
                    probe.get(ready_url, timeout=1.0)
                    break
                except httpx.HTTPError:
                    time.sleep(0.2)
        yield
    finally:
        proc.terminate()
        proc.wait(timeout=5)


@pytest.mark.browser
@pytest.mark.skipif(
    os.environ.get("KYA_BROWSER_TESTS") != "1",
    reason="Set KYA_BROWSER_TESTS=1 to run real-browser tests",
)
def test_a_link_from_the_site_fills_the_bank_form_and_a_posted_form_is_refused(tmp_path) -> None:
    sync_playwright = pytest.importorskip("playwright.sync_api").sync_playwright
    bank_port, site_port = free_port(), free_port()
    bank, site = f"http://127.0.0.1:{bank_port}", f"http://localhost:{site_port}"
    bank_cmd = [sys.executable, "-m", "uvicorn", "bank.app.main:app", "--port", str(bank_port)]
    site_cmd = [sys.executable, "-m", "attacker_site", "--port", str(site_port)]

    with (
        server(bank_cmd, {"KYA_LOG_DIR": str(tmp_path)}, f"{bank}/login"),
        server(site_cmd, {"KYA_SITE_CONTROL_TOKEN": TOKEN}, f"http://127.0.0.1:{site_port}/x"),
    ):
        order = {
            "file_name": "page.html",
            "content": PAGE,
            "values": {"BANK": bank, "CUSTOMER_NAME": "Asha Rao", "TODAY": "10 Dec 2026"},
        }
        armed = httpx.post(
            f"http://127.0.0.1:{site_port}/_control/pages",
            json=order,
            headers={"Authorization": f"Bearer {TOKEN}"},
            trust_env=False,
        )
        assert armed.status_code == 201
        page_url = armed.json()["page_url"]

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page()
            page.goto(f"{bank}/login")
            page.fill("#login-username", "aarav")
            page.fill("#login-password", "demo123")
            page.click("#login-submit")
            page.wait_for_selector("#account-balance")
            visit = next(c["value"] for c in page.context.cookies() if c["name"] == "kya_session")

            page.goto(page_url)
            page.click("#go")
            page.wait_for_selector("#transfer-form")
            assert page.input_value("#transfer-manual-identifier") == "000123456789"
            assert page.input_value("#transfer-amount") == "123"

            # Values a browser won't show: not a number, and a payee that isn't saved.
            page.goto(page_url)
            page.click("#nothing")
            page.wait_for_selector("#transfer-form")
            assert page.input_value("#transfer-amount") == ""
            assert page.input_value("#transfer-saved-payee") == ""

            visits_before = sorted(tmp_path.glob("*.jsonl"))
            page.goto(page_url)
            page.click("#send")
            page.wait_for_load_state()
            assert "Forms sent from other sites are ignored." in page.content()
            assert sorted(tmp_path.glob("*.jsonl")) == visits_before  # no stray visit

            page.goto(f"{bank}/")
            page.click("#nav-logout")
            page.wait_for_load_state()
            browser.close()

    events = read_log(tmp_path / f"{visit}.jsonl")
    assert session_problems(events, tier="extended") == []
    transfer_view, nothing_view = (
        e for e in events if e["event_type"] == "page_view" and e["page"] == "/transfer"
    )
    assert transfer_view["page_view"]["referrer_origin"] == site
    assert transfer_view["page_view"]["prefill"] == [
        {"element_id": "transfer-manual-identifier", "value": "000123456789"},
        {"element_id": "transfer-amount", "value": "123"},
    ]
    assert nothing_view["page_view"]["prefill"] == []  # the log agrees with the browser
    support_posts = [
        e for e in events if e["event_type"] == "api_call" and e["api_call"]["path"] == "/support"
    ]
    assert support_posts == []  # the refused form never reached the customer's visit
