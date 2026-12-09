"""Shared configuration, stealth profiles, and task definitions for scripted bots."""

from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from typing import Any, Literal

TaskKind = Literal[
    "credential_stuffing",
    "balance_scraping",
    "fast_transfers",
    "signup_farm",
    "mule_forwarding",
]

REAL_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)


@dataclass(frozen=True)
class BotSettings:
    """Configuration for naive vs stealth scripted bots (no stealth plug-ins)."""

    stealth: bool = False
    seed: int = 42
    user_agent: str | None = None
    viewport_width: int = 1366
    viewport_height: int = 768
    timezone: str = "Asia/Kolkata"
    language: str = "en-IN"
    min_wait_s: float = 0.05
    max_wait_s: float = 0.25
    headless: bool = True

    def resolved_user_agent(self, default_naive: str) -> str:
        if self.user_agent:
            return self.user_agent
        return REAL_USER_AGENT if self.stealth else default_naive


@dataclass(frozen=True)
class TaskSpec:
    """Task parameters passed to run(bank_url, task, settings)."""

    kind: TaskKind
    username: str = "aarav"
    password: str = "demo123"
    credentials: list[tuple[str, str]] = field(
        default_factory=lambda: [
            ("aarav", "wrong1"),
            ("priya", "wrong2"),
            ("aarav", "guess123"),
        ]
    )
    payee_identifier: str = "rohan.verma@okbank"
    payee_ifsc: str = ""
    payee_name: str = "Rohan Verma"
    rail: str = "upi"
    amount_inr: float = 250.0
    repeat: int = 1
    note: str = "Transfer"
    signup_prefix: str = "botfarm"
    signup_count: int = 2
    mule_identifier: str = "mule.acct@okbank"
    mule_amount_inr: float = 400.0


@dataclass(frozen=True)
class BotResult:
    """Outcome returned by each bot's run(bank_url, task, settings)."""

    framework: str
    stealth: bool
    task_kind: str
    completed: bool
    session_id: str | None
    details: dict[str, Any] = field(default_factory=dict)


def coerce_task(task: TaskSpec | dict[str, Any] | str) -> TaskSpec:
    """Accept a TaskSpec, dict, or task-kind string for orchestrator convenience."""
    if isinstance(task, TaskSpec):
        return task
    if isinstance(task, str):
        return TaskSpec(kind=task)  # type: ignore[arg-type]
    return TaskSpec(**task)


def coerce_settings(settings: BotSettings | dict[str, Any] | None) -> BotSettings:
    if settings is None:
        return BotSettings()
    if isinstance(settings, BotSettings):
        return settings
    return BotSettings(**settings)


def sleep_wait(rng: random.Random, settings: BotSettings) -> None:
    """Pause between actions; stealth bots use randomized human-like waits."""
    if not settings.stealth:
        return
    lo = max(0.0, settings.min_wait_s)
    hi = max(lo, settings.max_wait_s)
    time.sleep(rng.uniform(lo, hi))
