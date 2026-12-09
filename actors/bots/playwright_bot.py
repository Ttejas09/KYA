"""Playwright scripted bot (naive and stealth via config only, PLAN step 2.3)."""

from __future__ import annotations

import random
import time
from typing import Any

from playwright.sync_api import Page, sync_playwright

from actors.bots.tasks import (
    BotResult,
    BotSettings,
    TaskSpec,
    coerce_settings,
    coerce_task,
    sleep_wait,
)


def _login(
    page: Page, base: str, username: str, password: str, rng: random.Random, cfg: BotSettings
) -> None:
    page.goto(f"{base}/login", wait_until="domcontentloaded")
    sleep_wait(rng, cfg)
    page.fill("#login-username", username)
    sleep_wait(rng, cfg)
    page.fill("#login-password", password)
    sleep_wait(rng, cfg)
    page.click("#login-submit")
    page.wait_for_load_state("domcontentloaded")


def _flush_telemetry(page: Page) -> None:
    # Brief pause lets telemetry.js finish its initial /api/time + POST /events batch.
    page.wait_for_timeout(200)


def run(
    bank_url: str,
    task: TaskSpec | dict[str, Any] | str,
    settings: BotSettings | dict[str, Any] | None = None,
) -> BotResult:
    """Execute a scripted bot task using Playwright Chromium."""
    spec = coerce_task(task)
    cfg = coerce_settings(settings)
    rng = random.Random(cfg.seed)
    base = bank_url.rstrip("/")

    details: dict[str, Any] = {}
    completed = False
    session_id: str | None = None

    with sync_playwright() as p:
        launch_args = ["--no-proxy-server"]
        if cfg.stealth:
            launch_args.append("--disable-blink-features=AutomationControlled")
        browser = p.chromium.launch(headless=cfg.headless, args=launch_args)

        if cfg.stealth:
            context = browser.new_context(
                user_agent=cfg.resolved_user_agent("Playwright"),
                viewport={"width": cfg.viewport_width, "height": cfg.viewport_height},
                locale=cfg.language,
                timezone_id=cfg.timezone,
            )
            context.add_init_script(
                "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
            )
        else:
            context = browser.new_context()

        page = context.new_page()

        if spec.kind == "credential_stuffing":
            attempts = []
            for uname, pwd in spec.credentials:
                _login(page, base, uname, pwd, rng, cfg)
                attempts.append({"username": uname, "url": page.url})
                sleep_wait(rng, cfg)
            details["attempts"] = attempts
            completed = len(attempts) == len(spec.credentials)

        elif spec.kind == "balance_scraping":
            _login(page, base, spec.username, spec.password, rng, cfg)
            sleep_wait(rng, cfg)
            balance_el = page.locator("#account-balance")
            details["balance"] = balance_el.inner_text().strip() if balance_el.count() else None
            completed = details["balance"] is not None

        elif spec.kind == "fast_transfers":
            _login(page, base, spec.username, spec.password, rng, cfg)
            sleep_wait(rng, cfg)
            for _ in range(spec.repeat):
                page.goto(f"{base}/transfer", wait_until="domcontentloaded")
                sleep_wait(rng, cfg)
                page.select_option("#transfer-rail", spec.rail)
                page.fill("#transfer-manual-identifier", spec.payee_identifier)
                if spec.rail == "generic" and spec.payee_ifsc:
                    page.fill("#transfer-manual-ifsc", spec.payee_ifsc)
                page.fill("#transfer-manual-name", spec.payee_name)
                page.fill("#transfer-amount", str(spec.amount_inr))
                page.fill("#transfer-note", spec.note)
                sleep_wait(rng, cfg)
                page.click("#transfer-submit")
                page.wait_for_load_state("domcontentloaded")
                sleep_wait(rng, cfg)
            completed = page.locator("#flash-banner").count() > 0

        elif spec.kind == "signup_farm":
            created = []
            for idx in range(spec.signup_count):
                uname = f"{spec.signup_prefix}_{rng.randint(1000, 9999)}_{idx}"
                page.goto(f"{base}/signup", wait_until="domcontentloaded")
                sleep_wait(rng, cfg)
                page.fill("#signup-username", uname)
                page.fill("#signup-display-name", f"Synthetic {uname}")
                page.fill("#signup-password", spec.password)
                sleep_wait(rng, cfg)
                page.click("#signup-submit")
                page.wait_for_load_state("domcontentloaded")
                created.append(uname)
                if idx < spec.signup_count - 1:
                    sleep_wait(rng, cfg)
                    page.click("#nav-logout")
                    page.wait_for_load_state("domcontentloaded")
            details["created"] = created
            completed = page.locator("#account-balance").count() > 0

        elif spec.kind == "mule_forwarding":
            _login(page, base, spec.username, spec.password, rng, cfg)
            sleep_wait(rng, cfg)
            page.goto(f"{base}/requests", wait_until="domcontentloaded")
            sleep_wait(rng, cfg)
            page.goto(f"{base}/transfer", wait_until="domcontentloaded")
            sleep_wait(rng, cfg)
            page.select_option("#transfer-rail", "upi")
            page.fill("#transfer-manual-identifier", spec.mule_identifier)
            page.fill("#transfer-manual-name", "Mule Recipient")
            page.fill("#transfer-amount", str(spec.mule_amount_inr))
            page.fill("#transfer-note", "Forwarding")
            sleep_wait(rng, cfg)
            page.click("#transfer-submit")
            page.wait_for_load_state("domcontentloaded")
            completed = page.locator("#flash-banner").count() > 0

        _flush_telemetry(page)
        for cookie in context.cookies():
            if cookie["name"] == "kya_log_session":
                session_id = cookie["value"]
                break

        time.sleep(0.05)
        context.close()
        browser.close()

    return BotResult(
        framework="playwright",
        stealth=cfg.stealth,
        task_kind=spec.kind,
        completed=completed,
        session_id=session_id,
        details=details,
    )
