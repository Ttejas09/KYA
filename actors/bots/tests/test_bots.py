"""End-to-end tests for scripted bots against a live local mock bank (PLAN 2.3)."""

from __future__ import annotations

import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest

from actors.bots import BotSettings, TaskSpec, run_http, run_playwright, run_selenium
from common.contracts import read_log, session_problems

ROOT = Path(__file__).resolve().parents[3]
DATA_RAW = ROOT / "data" / "raw"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="module")
def bank_url(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    port = _free_port()
    url = f"http://127.0.0.1:{port}"
    log_file = tmp_path_factory.mktemp("bank") / "uvicorn.log"
    with log_file.open("w", encoding="utf-8") as log_fh:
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
            cwd=ROOT,
            stdout=log_fh,
            stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 20.0
            with httpx.Client(trust_env=False) as probe:
                while time.monotonic() < deadline:
                    if proc.poll() is not None:
                        raise RuntimeError(
                            f"Mock bank exited early ({proc.returncode}): "
                            f"{log_file.read_text(encoding='utf-8')}"
                        )
                    try:
                        r = probe.get(f"{url}/login", timeout=1.0)
                        if r.status_code == 200:
                            break
                    except httpx.HTTPError:
                        time.sleep(0.2)
                else:
                    raise RuntimeError("Mock bank server did not start in time")
            yield url
        finally:
            proc.terminate()
            proc.wait(timeout=5)


def _assert_valid_session_log(session_id: str | None) -> None:
    assert session_id is not None and session_id.startswith("S-")
    log_path = DATA_RAW / f"{session_id}.jsonl"
    assert log_path.exists(), f"Missing session log: {log_path}"
    events = read_log(log_path)
    assert session_problems(events, tier="extended") == []


@pytest.mark.parametrize("stealth", [False, True])
@pytest.mark.parametrize(
    "task",
    [
        TaskSpec(kind="credential_stuffing"),
        TaskSpec(kind="balance_scraping"),
        TaskSpec(kind="fast_transfers", amount_inr=120.0),
        TaskSpec(kind="signup_farm", signup_prefix="httpfarm", signup_count=2),
        TaskSpec(kind="mule_forwarding", mule_amount_inr=150.0),
    ],
)
def test_http_bot_all_tasks(bank_url: str, stealth: bool, task: TaskSpec) -> None:
    res = run_http(
        bank_url,
        task,
        BotSettings(stealth=stealth, seed=43 if stealth else 42, min_wait_s=0.01, max_wait_s=0.02),
    )
    assert res.completed is True
    _assert_valid_session_log(res.session_id)


@pytest.mark.parametrize("stealth", [False, True])
@pytest.mark.parametrize(
    "task",
    [
        TaskSpec(kind="credential_stuffing"),
        TaskSpec(kind="balance_scraping"),
        TaskSpec(kind="fast_transfers", amount_inr=110.0),
        TaskSpec(kind="signup_farm", signup_prefix="pwfarm", signup_count=2),
        TaskSpec(kind="mule_forwarding", mule_amount_inr=130.0),
    ],
)
def test_playwright_bot_all_tasks(bank_url: str, stealth: bool, task: TaskSpec) -> None:
    res = run_playwright(
        bank_url,
        task,
        BotSettings(stealth=stealth, seed=43 if stealth else 42, min_wait_s=0.01, max_wait_s=0.02),
    )
    assert res.completed is True
    _assert_valid_session_log(res.session_id)


@pytest.mark.parametrize("stealth", [False, True])
@pytest.mark.parametrize(
    "task",
    [
        TaskSpec(kind="credential_stuffing"),
        TaskSpec(kind="balance_scraping"),
        TaskSpec(kind="fast_transfers", amount_inr=105.0),
        TaskSpec(kind="signup_farm", signup_prefix="selfarm", signup_count=2),
        TaskSpec(kind="mule_forwarding", mule_amount_inr=125.0),
    ],
)
def test_selenium_bot_all_tasks(bank_url: str, stealth: bool, task: TaskSpec) -> None:
    res = run_selenium(
        bank_url,
        task,
        BotSettings(stealth=stealth, seed=43 if stealth else 42, min_wait_s=0.01, max_wait_s=0.02),
    )
    assert res.completed is True
    _assert_valid_session_log(res.session_id)
