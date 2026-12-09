"""Playwright scripted bot (naive and stealth via config only, PLAN 2.3, K2–K8)."""

from __future__ import annotations

import random
from typing import Any

from playwright.sync_api import BrowserContext, Page, sync_playwright

from actors.bots.tasks import (
    TYPOLOGY_FOR_TASK,
    BotResult,
    BotSettings,
    TaskSpec,
    coerce_settings,
    coerce_task,
    generate_synthetic_identity,
    parse_balance_inr,
    sleep_wait,
)


def _collect_sid(context: BrowserContext, session_ids: list[str]) -> None:
    for cookie in context.cookies():
        if cookie["name"] == "kya_session":
            sid = cookie["value"]
            if sid and (not session_ids or session_ids[-1] != sid):
                session_ids.append(sid)
            break


def _fill_login(
    page: Page,
    base: str,
    username: str,
    password: str,
    rng: random.Random,
    cfg: BotSettings,
) -> None:
    if not page.url.startswith(f"{base}/login"):
        page.goto(f"{base}/login", wait_until="domcontentloaded")
    sleep_wait(rng, cfg)
    page.fill("#login-username", username)
    sleep_wait(rng, cfg)
    page.fill("#login-password", password)
    sleep_wait(rng, cfg)
    page.click("#login-submit")
    page.wait_for_load_state("domcontentloaded")


def run(
    bank_url: str,
    task: TaskSpec | dict[str, Any] | str,
    settings: BotSettings | dict[str, Any] | None = None,
) -> BotResult:
    """Execute a scripted bot task using Playwright Chromium."""
    spec = coerce_task(task)
    cfg = coerce_settings(settings)
    cfg.validate_mimicry()
    rng = random.Random(cfg.seed)
    base = bank_url.rstrip("/")

    width, height = cfg.resolved_viewport(rng)
    details: dict[str, Any] = {}
    session_ids: list[str] = []
    completed = False

    try:
        with sync_playwright() as p:
            launch_args = ["--no-proxy-server"]
            if cfg.stealth:
                launch_args.extend(
                    ["--disable-blink-features=AutomationControlled", f"--lang={cfg.language}"]
                )
            browser = p.chromium.launch(headless=cfg.headless, args=launch_args)
            ua = cfg.resolved_user_agent("Playwright", browser_version=browser.version)

            if cfg.stealth:
                context = browser.new_context(
                    user_agent=ua,
                    viewport={"width": width, "height": height},
                    locale=cfg.language,
                    timezone_id=cfg.timezone,
                    extra_http_headers={"Accept-Language": cfg.language},
                )
                # No script redefines navigator.webdriver: the AutomationControlled flag above
                # already makes it false, as in a person's Chrome. Redefining it as undefined
                # would itself give the bot away (telemetry would log null, never seen from
                # people).
            else:
                context = browser.new_context(viewport={"width": width, "height": height})

            page = context.new_page()

            if spec.kind == "credential_stuffing":
                attempts = []
                for uname, pwd in spec.credentials:
                    _fill_login(page, base, uname, pwd, rng, cfg)
                    _collect_sid(context, session_ids)
                    succeeded = page.locator("#account-balance").count() > 0
                    attempts.append({"username": uname, "succeeded": succeeded})
                    if succeeded:
                        details["balance"] = parse_balance_inr(
                            page.locator("#account-balance").inner_text()
                        )
                        break
                    sleep_wait(rng, cfg)
                details["attempts"] = attempts
                completed = len(attempts) > 0

            elif spec.kind == "balance_scraping":
                _fill_login(page, base, spec.username, spec.password, rng, cfg)
                _collect_sid(context, session_ids)
                balances: list[float | None] = []
                for _ in range(spec.scrape_count):
                    page.goto(f"{base}/", wait_until="domcontentloaded")
                    _collect_sid(context, session_ids)
                    el = page.locator("#account-balance")
                    balances.append(parse_balance_inr(el.inner_text()) if el.count() else None)
                    sleep_wait(rng, cfg)
                details["reads"] = len(balances)
                details["last_balance"] = balances[-1] if balances else None
                completed = len(balances) == spec.scrape_count and all(
                    b is not None for b in balances
                )

            elif spec.kind == "mule_forwarding":
                _fill_login(page, base, spec.username, spec.password, rng, cfg)
                _collect_sid(context, session_ids)
                el = page.locator("#account-balance")
                balance = parse_balance_inr(el.inner_text()) if el.count() else None
                if balance is not None and balance > spec.remainder_inr:
                    send_amt = round(balance - spec.remainder_inr, 2)
                    sleep_wait(rng, cfg)
                    page.goto(f"{base}/transfer", wait_until="domcontentloaded")
                    sleep_wait(rng, cfg)
                    page.select_option("#transfer-rail", spec.rail)
                    page.fill("#transfer-manual-identifier", spec.payee_identifier)
                    if spec.rail == "generic" and spec.payee_ifsc:
                        page.fill("#transfer-manual-ifsc", spec.payee_ifsc)
                    page.fill("#transfer-manual-name", spec.payee_name)
                    page.fill("#transfer-amount", str(send_amt))
                    page.fill("#transfer-note", spec.note)
                    sleep_wait(rng, cfg)
                    page.click("#transfer-submit")
                    page.wait_for_load_state("domcontentloaded")
                    details["forwarded_amount"] = send_amt
                    completed = page.locator("#flash-banner").count() > 0

            elif spec.kind == "signup_farm":
                created = []
                for idx in range(spec.signup_count):
                    uname, display_name = generate_synthetic_identity(rng, spec.signup_prefix, idx)
                    page.goto(f"{base}/signup", wait_until="domcontentloaded")
                    _collect_sid(context, session_ids)
                    sleep_wait(rng, cfg)
                    page.fill("#signup-username", uname)
                    page.fill("#signup-display-name", display_name)
                    page.fill("#signup-password", spec.password)
                    sleep_wait(rng, cfg)
                    page.click("#signup-submit")
                    page.wait_for_load_state("domcontentloaded")
                    _collect_sid(context, session_ids)
                    created.append(uname)
                    sleep_wait(rng, cfg)
                    if page.locator("#nav-logout").count() > 0:
                        page.click("#nav-logout")
                        page.wait_for_load_state("domcontentloaded")
                details["created"] = created
                completed = len(created) == spec.signup_count

            page.wait_for_timeout(200)
            if spec.kind != "signup_farm":
                _collect_sid(context, session_ids)
            context.close()
            browser.close()
    except Exception as exc:
        details["error"] = str(exc)
        completed = False

    return BotResult(
        framework="playwright",
        stealth=cfg.stealth,
        task_kind=spec.kind,
        typology=TYPOLOGY_FOR_TASK[spec.kind],
        mimicry_level=cfg.mimicry_level,
        completed=completed,
        session_ids=session_ids,
        details=details,
    )
