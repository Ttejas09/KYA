"""Shared configuration, stealth profiles, and task definitions for scripted bots (K2–K8)."""

from __future__ import annotations

import random
import re
import time
from dataclasses import dataclass, field
from typing import Any, Literal

TaskKind = Literal[
    "credential_stuffing",
    "balance_scraping",
    "mule_forwarding",
    "signup_farm",
]

TYPOLOGY_FOR_TASK: dict[str, str] = {
    "credential_stuffing": "credential_stuffing",
    "balance_scraping": "scraping",
    "mule_forwarding": "mule_farming",
    "signup_farm": "synthetic_identity_onboarding",
}

TASK_ALIASES: dict[str, TaskKind] = {
    "credential_stuffing": "credential_stuffing",
    "balance_scraping": "balance_scraping",
    "scraping": "balance_scraping",
    "mule_forwarding": "mule_forwarding",
    "mule_farming": "mule_forwarding",
    "signup_farm": "signup_farm",
    "synthetic_identity_onboarding": "signup_farm",
}

STEALTH_VIEWPORTS: tuple[tuple[int, int], ...] = (
    (1366, 768),
    (1440, 900),
    (1536, 864),
    (1920, 1080),
)
NAIVE_VIEWPORT: tuple[int, int] = (800, 600)

_FIRST_NAMES = ("rohit", "neha", "vikas", "pooja", "aman", "divya", "tarun", "isha")
_LAST_NAMES = ("joshi", "kulkarni", "menon", "kapoor", "sinha", "desai", "bhat", "iyer")
_BALANCE_NUMBER_RE = re.compile(r"([0-9]+(?:\.[0-9]+)?)")


def default_stealth_user_agent(browser_version: str = "131.0.0.0") -> str:
    """The user agent a real desktop Chrome of this version sends.

    Chrome's reduced user agent shows only the major version ("Chrome/159.0.0.0"); the full
    build number ("159.0.8154.6") never appears there. Copying the full number would make a
    "stealth" bot easy to spot, so only the major version is used.
    """
    major = browser_version.split(".")[0]
    return (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        f"Chrome/{major}.0.0.0 Safari/537.36"
    )


@dataclass(frozen=True)
class BotSettings:
    """Configuration for naive vs stealth scripted bots (no stealth plug-ins)."""

    stealth: bool = False
    seed: int = 42
    mimicry_level: int = 0
    user_agent: str | None = None
    viewport_width: int | None = None
    viewport_height: int | None = None
    timezone: str = "Asia/Kolkata"
    language: str = "en-IN"
    min_wait_s: float = 0.05
    max_wait_s: float = 0.25
    headless: bool = True

    def validate_mimicry(self, framework: str | None = None) -> None:
        if self.mimicry_level not in (0, 1, 2, 3):
            raise ValueError(f"Invalid mimicry_level: {self.mimicry_level}")
        if framework == "httpx" and self.mimicry_level > 0:
            raise ValueError("Plain-HTTP bots have no browser input channel; use mimicry_level=0")

    def resolved_viewport(self, rng: random.Random) -> tuple[int, int]:
        if self.viewport_width is not None and self.viewport_height is not None:
            return self.viewport_width, self.viewport_height
        if self.stealth:
            return rng.choice(STEALTH_VIEWPORTS)
        return NAIVE_VIEWPORT

    def resolved_user_agent(self, default_naive: str, browser_version: str = "131.0.0.0") -> str:
        if self.user_agent:
            return self.user_agent
        return default_stealth_user_agent(browser_version) if self.stealth else default_naive


@dataclass(frozen=True)
class TaskSpec:
    """Task parameters passed to run(bank_url, task, settings)."""

    kind: TaskKind
    username: str = "kiran.m"
    password: str = "demo123"
    credentials: list[tuple[str, str]] = field(
        default_factory=lambda: [
            ("aarav", "wrong1"),
            ("priya", "wrong2"),
            ("aarav", "guess99"),
            ("aarav", "demo123"),
        ]
    )
    scrape_count: int = 25
    payee_identifier: str = "suresh.k@okfake"
    payee_ifsc: str = ""
    payee_name: str = "Suresh Kumar"
    rail: str = "upi"
    remainder_inr: float = 500.0
    note: str = "Settlement"
    signup_prefix: str = "user"
    signup_count: int = 2


@dataclass(frozen=True)
class BotResult:
    """Outcome returned by each bot's run(bank_url, task, settings)."""

    framework: str
    stealth: bool
    task_kind: str
    typology: str
    mimicry_level: int
    completed: bool
    session_ids: list[str]
    details: dict[str, Any] = field(default_factory=dict)


def coerce_task(task: TaskSpec | dict[str, Any] | str) -> TaskSpec:
    if isinstance(task, TaskSpec):
        return task
    if isinstance(task, str):
        resolved = TASK_ALIASES.get(task, task)
        return TaskSpec(kind=resolved)  # type: ignore[arg-type]
    return TaskSpec(**task)


def coerce_settings(settings: BotSettings | dict[str, Any] | None) -> BotSettings:
    if settings is None:
        return BotSettings()
    if isinstance(settings, BotSettings):
        return settings
    return BotSettings(**settings)


def sleep_wait(rng: random.Random, settings: BotSettings) -> None:
    """Fixed wait for naive bots, jittered wait for stealth bots (K3, K6)."""
    lo = max(0.0, settings.min_wait_s)
    if not settings.stealth:
        if lo > 0:
            time.sleep(lo)
        return
    hi = max(lo, settings.max_wait_s)
    time.sleep(rng.uniform(lo, hi))


def parse_balance_inr(text: str) -> float | None:
    """Extract numeric rupee balance from '#account-balance' text."""
    cleaned = text.replace(",", "")
    match = _BALANCE_NUMBER_RE.search(cleaned)
    return float(match.group(1)) if match else None


def generate_synthetic_identity(rng: random.Random, prefix: str, idx: int) -> tuple[str, str]:
    """Generate an ordinary synthetic (username, display_name) pair without label words (K2)."""
    first = rng.choice(_FIRST_NAMES)
    last = rng.choice(_LAST_NAMES)
    suffix = rng.randint(1000, 9999)
    username = f"{prefix}_{first}_{suffix}_{idx}"
    display_name = f"{first.title()} {last.title()}"
    return username, display_name
