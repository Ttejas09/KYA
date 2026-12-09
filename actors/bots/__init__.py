"""Scripted bots for KYA (PLAN step 2.3): Selenium, Playwright, and plain HTTP."""

from actors.bots.http_bot import run as run_http
from actors.bots.playwright_bot import run as run_playwright
from actors.bots.selenium_bot import run as run_selenium
from actors.bots.tasks import BotResult, BotSettings, TaskSpec

__all__ = [
    "BotResult",
    "BotSettings",
    "TaskSpec",
    "run_http",
    "run_playwright",
    "run_selenium",
]
