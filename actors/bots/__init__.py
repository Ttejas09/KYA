"""Scripted bots for KYA (PLAN step 2.3): Selenium, Playwright, and plain HTTP.

Selenium and Playwright are imported lazily so `python kya.py test` works in a
standard `.[dev]` setup without the `actors` optional dependencies (K1).
"""

from __future__ import annotations

from typing import Any

from actors.bots.tasks import TYPOLOGY_FOR_TASK, BotResult, BotSettings, TaskSpec


def run_http(
    bank_url: str,
    task: TaskSpec | dict[str, Any] | str,
    settings: BotSettings | dict[str, Any] | None = None,
) -> BotResult:
    from actors.bots.http_bot import run

    return run(bank_url, task, settings)


def run_playwright(
    bank_url: str,
    task: TaskSpec | dict[str, Any] | str,
    settings: BotSettings | dict[str, Any] | None = None,
) -> BotResult:
    from actors.bots.playwright_bot import run

    return run(bank_url, task, settings)


def run_selenium(
    bank_url: str,
    task: TaskSpec | dict[str, Any] | str,
    settings: BotSettings | dict[str, Any] | None = None,
) -> BotResult:
    from actors.bots.selenium_bot import run

    return run(bank_url, task, settings)


__all__ = [
    "BotResult",
    "BotSettings",
    "TYPOLOGY_FOR_TASK",
    "TaskSpec",
    "run_http",
    "run_playwright",
    "run_selenium",
]
