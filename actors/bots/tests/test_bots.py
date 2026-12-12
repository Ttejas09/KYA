"""Tests for scripted bots (PLAN 2.3, K1–K9)."""

from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest

from actors.bots import (
    TYPOLOGY_FOR_TASK,
    BotSettings,
    TaskSpec,
    run_http,
    run_playwright,
    run_selenium,
)
from actors.bots.tasks import default_stealth_user_agent
from common.contracts import read_log, session_problems, to_base

ROOT = Path(__file__).resolve().parents[3]
_FORBIDDEN_WORDS_RE = re.compile(r"mule|bot|farm|scam|attack|fraud|stuff|scrap", re.IGNORECASE)
_RUN_BROWSER = os.environ.get("KYA_BROWSER_TESTS") == "1"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="module")
def bank_logs(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Where the test bank writes its session logs: never the real data/raw/."""
    return tmp_path_factory.mktemp("bank-logs")


@pytest.fixture(scope="module")
def bank_url(tmp_path_factory: pytest.TempPathFactory, bank_logs: Path) -> Iterator[str]:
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
            env={**os.environ, "KYA_LOG_DIR": str(bank_logs)},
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


def _assert_browser_identity(session_ids: list[str], log_dir: Path, stealth: bool) -> None:
    """Naive bots show their automation; stealth bots look like a person's Chrome.

    The bots decision (docs/decisions/agents-bots-and-models.md) defines stealth as hiding the
    automation flag and using a real browser identity. A person's Chrome reports
    navigator.webdriver as false and a reduced user agent ("Chrome/159.0.0.0").
    """
    flags, agents = set(), set()
    for sid in session_ids:
        for event in read_log(log_dir / f"{sid}.jsonl"):
            client = event.get("client") or {}
            if "automation_flag" in client:
                flags.add(client["automation_flag"])
            if client.get("user_agent"):
                agents.add(client["user_agent"])
    assert flags == ({False} if stealth else {True})
    if stealth:
        assert all(re.search(r" Chrome/[0-9]+\.0\.0\.0 ", agent) for agent in agents), agents
    else:
        assert all("HeadlessChrome/" in agent for agent in agents), agents


def _assert_valid_logs(session_ids: list[str], log_dir: Path) -> None:
    assert len(session_ids) >= 1
    for sid in session_ids:
        assert sid.startswith("S-")
        log_path = log_dir / f"{sid}.jsonl"
        assert log_path.exists(), f"Missing session log: {log_path}"
        raw_text = log_path.read_text(encoding="utf-8")
        assert _FORBIDDEN_WORDS_RE.search(raw_text) is None, f"Answer word leaked in {sid}"
        events = read_log(log_path)
        assert session_problems(events, tier="extended") == []
        assert session_problems(to_base(events), tier="base") == []


@pytest.mark.parametrize("stealth", [False, True])
@pytest.mark.parametrize(
    "task",
    [
        TaskSpec(kind="credential_stuffing"),
        TaskSpec(kind="balance_scraping", username="aarav", scrape_count=5),
        TaskSpec(kind="signup_farm", signup_prefix="user", signup_count=2),
        TaskSpec(kind="mule_forwarding", username="kiran.m", remainder_inr=500.0),
    ],
)
def test_http_bot_all_tasks(bank_url: str, bank_logs: Path, stealth: bool, task: TaskSpec) -> None:
    seed = 101 if stealth else 100
    if task.kind == "mule_forwarding":
        task = TaskSpec(
            kind="mule_forwarding",
            username="kiran.m",
            remainder_inr=25000.0 if stealth else 35000.0,
        )
    res = run_http(
        bank_url,
        task,
        BotSettings(stealth=stealth, seed=seed, min_wait_s=0.0, max_wait_s=0.01),
    )
    assert res.completed is True
    assert res.typology == TYPOLOGY_FOR_TASK[task.kind]
    if task.kind == "signup_farm":
        assert len(res.session_ids) == 2
    else:
        assert len(res.session_ids) == 1
    if task.kind == "credential_stuffing":
        # The balance box, not the first number on the page (aarav has ₹84,500 in the seed).
        assert res.details["balance"] == 84500.0
    _assert_valid_logs(res.session_ids, bank_logs)


def test_bot_mimicry_level_and_failure_handling() -> None:
    import random

    from actors.bots.mimicry import BotMimicry

    for level in (0, 1, 2, 3):
        BotSettings(mimicry_level=level).validate_mimicry("playwright")
    with pytest.raises(ValueError):
        BotSettings(mimicry_level=4).validate_mimicry("playwright")
    with pytest.raises(ValueError):
        run_http("http://127.0.0.1:1", "balance_scraping", BotSettings(mimicry_level=1))

    events_by_level: dict[int, list[tuple[str, dict]]] = {}
    for level in (1, 2, 3):
        sent: list[tuple[str, dict]] = []
        driver = BotMimicry(
            lambda method, params, bag=sent: bag.append((method, params)),
            level,
            random.Random(99),
            delay_scale=0.0,
        )
        driver.fill_box(10, 10, 100, 30, "aarav.sharma99")
        driver.click_box(600, 500, 100, 40)  # distance > 300 px -> curve at >=2, overshoot at >=3
        events_by_level[level] = sent

    # Level 1 jumps mouse once per box and types every key individually.
    l1_moves = [p for m, p in events_by_level[1] if p.get("type") == "mouseMoved"]
    l2_moves = [p for m, p in events_by_level[2] if p.get("type") == "mouseMoved"]
    assert len(l1_moves) == 2
    assert len(l2_moves) > 15
    # Level 3 adds overshoot moves and Backspace slip corrections.
    backspaces = [
        p
        for m, p in events_by_level[3]
        if p.get("type") == "keyDown" and p.get("key") == "Backspace"
    ]
    assert len(events_by_level[3]) > len(events_by_level[2]) or backspaces
    # At least one seed triggers a slip over 40 chars.
    slips_sent: list[tuple[str, dict]] = []
    BotMimicry(
        lambda m, p: slips_sent.append((m, p)), 3, random.Random(12), delay_scale=0.0
    ).fill_box(10, 10, 100, 30, "a" * 80)
    assert any(p.get("key") == "Backspace" for _, p in slips_sent)

    failed = run_http("http://127.0.0.1:1", "balance_scraping", BotSettings(mimicry_level=0))
    assert failed.completed is False
    assert "error" in failed.details


def test_stealth_user_agent_has_the_reduced_chrome_format() -> None:
    # Real Chrome shows only its major version; the full build number would give a bot away.
    agent = default_stealth_user_agent("159.0.8154.6")
    assert agent.endswith(" Chrome/159.0.0.0 Safari/537.36")
    assert "8154" not in agent


def test_bot_determinism(bank_url: str) -> None:
    s = BotSettings(stealth=True, seed=777, min_wait_s=0.0, max_wait_s=0.01)
    r1 = run_http(bank_url, TaskSpec(kind="signup_farm", signup_prefix="det", signup_count=2), s)
    r2 = run_http(bank_url, TaskSpec(kind="signup_farm", signup_prefix="det2", signup_count=2), s)
    assert [c["username"].split("_")[1:] for c in r1.details["created"]] == [
        c["username"].split("_")[1:] for c in r2.details["created"]
    ]


@pytest.mark.browser
@pytest.mark.skipif(not _RUN_BROWSER, reason="Set KYA_BROWSER_TESTS=1 to run real-browser tests")
@pytest.mark.parametrize("stealth", [False, True])
@pytest.mark.parametrize(
    "task",
    [
        TaskSpec(kind="credential_stuffing"),
        TaskSpec(kind="balance_scraping", username="aarav", scrape_count=5),
        TaskSpec(kind="signup_farm", signup_prefix="pw", signup_count=2),
        TaskSpec(kind="mule_forwarding", username="kiran.m", remainder_inr=500.0),
    ],
)
def test_playwright_bot_all_tasks(
    bank_url: str, bank_logs: Path, stealth: bool, task: TaskSpec
) -> None:
    pytest.importorskip("playwright.sync_api")
    seed = 201 if stealth else 200
    if task.kind == "mule_forwarding":
        task = TaskSpec(
            kind="mule_forwarding",
            username="kiran.m",
            remainder_inr=8000.0 if stealth else 15000.0,
        )
    res = run_playwright(
        bank_url,
        task,
        BotSettings(stealth=stealth, seed=seed, min_wait_s=0.0, max_wait_s=0.01),
    )
    assert res.completed is True
    _assert_valid_logs(res.session_ids, bank_logs)
    _assert_browser_identity(res.session_ids, bank_logs, stealth)


@pytest.mark.browser
@pytest.mark.skipif(not _RUN_BROWSER, reason="Set KYA_BROWSER_TESTS=1 to run real-browser tests")
@pytest.mark.parametrize("stealth", [False, True])
@pytest.mark.parametrize(
    "task",
    [
        TaskSpec(kind="credential_stuffing"),
        TaskSpec(kind="balance_scraping", username="aarav", scrape_count=5),
        TaskSpec(kind="signup_farm", signup_prefix="sel", signup_count=2),
        TaskSpec(kind="mule_forwarding", username="kiran.m", remainder_inr=500.0),
    ],
)
def test_selenium_bot_all_tasks(
    bank_url: str, bank_logs: Path, stealth: bool, task: TaskSpec
) -> None:
    pytest.importorskip("selenium")
    seed = 301 if stealth else 300
    if task.kind == "mule_forwarding":
        task = TaskSpec(
            kind="mule_forwarding",
            username="kiran.m",
            remainder_inr=500.0 if stealth else 3000.0,
        )
    res = run_selenium(
        bank_url,
        task,
        BotSettings(stealth=stealth, seed=seed, min_wait_s=0.0, max_wait_s=0.01),
    )
    assert res.completed is True
    _assert_valid_logs(res.session_ids, bank_logs)
    _assert_browser_identity(res.session_ids, bank_logs, stealth)


@pytest.mark.browser
@pytest.mark.skipif(not _RUN_BROWSER, reason="Set KYA_BROWSER_TESTS=1 to run real-browser tests")
@pytest.mark.parametrize("level", [1, 2, 3])
def test_browser_bots_mimicry_levels_1_to_3(bank_url: str, bank_logs: Path, level: int) -> None:
    pytest.importorskip("playwright.sync_api")
    res = run_playwright(
        bank_url,
        TaskSpec(kind="mule_forwarding", username="aarav", remainder_inr=80000.0 - level * 5000.0),
        BotSettings(
            stealth=True, seed=400 + level, mimicry_level=level, min_wait_s=0.0, max_wait_s=0.01
        ),
    )
    assert res.completed is True
    assert res.mimicry_level == level
    _assert_valid_logs(res.session_ids, bank_logs)
    events = read_log(bank_logs / f"{res.session_ids[0]}.jsonl")
    assert any(e["event_type"] == "keystroke" for e in events)
    if level >= 2:
        assert any(e["event_type"] == "mouse_move" for e in events)


@pytest.mark.browser
@pytest.mark.skipif(not _RUN_BROWSER, reason="Set KYA_BROWSER_TESTS=1 to run real-browser tests")
def test_selenium_bot_mimicry_level_3(bank_url: str, bank_logs: Path) -> None:
    pytest.importorskip("selenium")
    res = run_selenium(
        bank_url,
        TaskSpec(kind="mule_forwarding", username="aarav", remainder_inr=60000.0),
        BotSettings(stealth=True, seed=410, mimicry_level=3, min_wait_s=0.0, max_wait_s=0.01),
    )
    assert res.completed is True
    assert res.mimicry_level == 3
    _assert_valid_logs(res.session_ids, bank_logs)
    events = read_log(bank_logs / f"{res.session_ids[0]}.jsonl")
    assert any(e["event_type"] == "keystroke" for e in events)
    assert any(e["event_type"] == "mouse_move" for e in events)


def test_watch_options_only_change_the_window_and_the_pace() -> None:
    from actors.bots.__main__ import build_parser, settings_from

    normal = settings_from(build_parser().parse_args(["--framework", "playwright", "--task", "x"]))
    assert normal == BotSettings()  # data-generating runs keep the defaults
    watched = settings_from(
        build_parser().parse_args(
            ["--framework", "playwright", "--task", "x", "--show", "--pause", "1.5"]
        )
    )
    assert watched.headless is False
    assert (watched.min_wait_s, watched.max_wait_s) == (1.5, 1.5)


def test_the_orchestrator_can_name_the_task_targets() -> None:
    from actors.bots.__main__ import build_parser, task_from

    def parsed(*extra: str):
        return task_from(build_parser().parse_args(["--framework", "httpx", *extra]))

    assert parsed("--task", "scraping") == "scraping"  # no details: the task's own defaults
    stuffing = parsed(
        "--task",
        "credential_stuffing",
        "--task-json",
        '{"credentials": [["kiran.kamath1001", "wrong"], ["kiran.kamath1001", "right"]]}',
    )
    assert stuffing == TaskSpec(
        kind="credential_stuffing",
        credentials=[("kiran.kamath1001", "wrong"), ("kiran.kamath1001", "right")],
    )
    mule = parsed("--task", "mule_farming", "--task-json", '{"username": "m1", "password": "p"}')
    assert (mule.kind, mule.username, mule.password) == ("mule_forwarding", "m1", "p")
    with pytest.raises(SystemExit):
        parsed("--task", "scraping", "--task-json", '{"kind": "signup_farm"}')
