"""Selenium scripted bot (naive and stealth via config only, PLAN step 2.3)."""

from __future__ import annotations

import os
import random
import time
from typing import Any

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

from actors.bots.tasks import (
    BotResult,
    BotSettings,
    TaskSpec,
    coerce_settings,
    coerce_task,
    sleep_wait,
)


def _ensure_local_no_proxy() -> None:
    for key in ("NO_PROXY", "no_proxy"):
        existing = os.environ.get(key, "")
        parts = [p.strip() for p in existing.split(",") if p.strip()]
        for host in ("127.0.0.1", "localhost"):
            if host not in parts:
                parts.append(host)
        os.environ[key] = ",".join(parts)


def _build_driver(cfg: BotSettings) -> webdriver.Chrome:
    _ensure_local_no_proxy()
    opts = Options()
    if cfg.headless:
        opts.add_argument("--headless=new")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--no-proxy-server")

    if cfg.stealth:
        opts.add_argument("--disable-blink-features=AutomationControlled")
        opts.add_argument(f"--window-size={cfg.viewport_width},{cfg.viewport_height}")
        opts.add_argument(f"--lang={cfg.language}")
        opts.add_argument(f"--user-agent={cfg.resolved_user_agent('Selenium')}")
        opts.add_experimental_option("excludeSwitches", ["enable-automation"])
        opts.add_experimental_option("useAutomationExtension", False)
    elif cfg.user_agent:
        opts.add_argument(f"--user-agent={cfg.user_agent}")

    driver = webdriver.Chrome(options=opts)
    if cfg.stealth:
        driver.execute_cdp_cmd(
            "Page.addScriptToEvaluateOnNewDocument",
            {"source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"},
        )
        driver.execute_cdp_cmd("Emulation.setTimezoneOverride", {"timezoneId": cfg.timezone})
    return driver


def _wait_id(driver: webdriver.Chrome, element_id: str, timeout: float = 5.0) -> None:
    WebDriverWait(driver, timeout).until(EC.presence_of_element_located((By.ID, element_id)))


def _login(
    driver: webdriver.Chrome,
    base: str,
    username: str,
    password: str,
    rng: random.Random,
    cfg: BotSettings,
    expect_success: bool = True,
) -> None:
    driver.get(f"{base}/login")
    sleep_wait(rng, cfg)
    driver.find_element(By.ID, "login-username").send_keys(username)
    sleep_wait(rng, cfg)
    driver.find_element(By.ID, "login-password").send_keys(password)
    sleep_wait(rng, cfg)
    driver.find_element(By.ID, "login-submit").click()
    _wait_id(driver, "account-balance" if expect_success else "error-banner")


def run(
    bank_url: str,
    task: TaskSpec | dict[str, Any] | str,
    settings: BotSettings | dict[str, Any] | None = None,
) -> BotResult:
    """Execute a scripted bot task using Selenium Chrome."""
    spec = coerce_task(task)
    cfg = coerce_settings(settings)
    rng = random.Random(cfg.seed)
    base = bank_url.rstrip("/")

    details: dict[str, Any] = {}
    completed = False
    session_id: str | None = None

    driver = _build_driver(cfg)
    try:
        if spec.kind == "credential_stuffing":
            attempts = []
            for uname, pwd in spec.credentials:
                _login(driver, base, uname, pwd, rng, cfg, expect_success=False)
                attempts.append({"username": uname, "url": driver.current_url})
                sleep_wait(rng, cfg)
            details["attempts"] = attempts
            completed = len(attempts) == len(spec.credentials)

        elif spec.kind == "balance_scraping":
            _login(driver, base, spec.username, spec.password, rng, cfg)
            sleep_wait(rng, cfg)
            bal = driver.find_elements(By.ID, "account-balance")
            details["balance"] = bal[0].text.strip() if bal else None
            completed = details["balance"] is not None

        elif spec.kind == "fast_transfers":
            _login(driver, base, spec.username, spec.password, rng, cfg)
            sleep_wait(rng, cfg)
            for _ in range(spec.repeat):
                driver.get(f"{base}/transfer")
                sleep_wait(rng, cfg)
                Select(driver.find_element(By.ID, "transfer-rail")).select_by_value(spec.rail)
                driver.find_element(By.ID, "transfer-manual-identifier").send_keys(
                    spec.payee_identifier
                )
                if spec.rail == "generic" and spec.payee_ifsc:
                    driver.find_element(By.ID, "transfer-manual-ifsc").send_keys(spec.payee_ifsc)
                driver.find_element(By.ID, "transfer-manual-name").send_keys(spec.payee_name)
                driver.find_element(By.ID, "transfer-amount").send_keys(str(spec.amount_inr))
                driver.find_element(By.ID, "transfer-note").send_keys(spec.note)
                sleep_wait(rng, cfg)
                driver.find_element(By.ID, "transfer-submit").click()
                _wait_id(driver, "flash-banner")
                sleep_wait(rng, cfg)
            completed = len(driver.find_elements(By.ID, "flash-banner")) > 0

        elif spec.kind == "signup_farm":
            created = []
            for idx in range(spec.signup_count):
                uname = f"{spec.signup_prefix}_{rng.randint(1000, 9999)}_{idx}"
                driver.get(f"{base}/signup")
                sleep_wait(rng, cfg)
                driver.find_element(By.ID, "signup-username").send_keys(uname)
                driver.find_element(By.ID, "signup-display-name").send_keys(f"Synthetic {uname}")
                driver.find_element(By.ID, "signup-password").send_keys(spec.password)
                sleep_wait(rng, cfg)
                driver.find_element(By.ID, "signup-submit").click()
                _wait_id(driver, "account-balance")
                created.append(uname)
                if idx < spec.signup_count - 1:
                    sleep_wait(rng, cfg)
                    driver.find_element(By.ID, "nav-logout").click()
                    _wait_id(driver, "login-username")
            details["created"] = created
            completed = len(driver.find_elements(By.ID, "account-balance")) > 0

        elif spec.kind == "mule_forwarding":
            _login(driver, base, spec.username, spec.password, rng, cfg)
            sleep_wait(rng, cfg)
            driver.get(f"{base}/requests")
            sleep_wait(rng, cfg)
            driver.get(f"{base}/transfer")
            sleep_wait(rng, cfg)
            Select(driver.find_element(By.ID, "transfer-rail")).select_by_value("upi")
            driver.find_element(By.ID, "transfer-manual-identifier").send_keys(spec.mule_identifier)
            driver.find_element(By.ID, "transfer-manual-name").send_keys("Mule Recipient")
            driver.find_element(By.ID, "transfer-amount").send_keys(str(spec.mule_amount_inr))
            driver.find_element(By.ID, "transfer-note").send_keys("Forwarding")
            sleep_wait(rng, cfg)
            driver.find_element(By.ID, "transfer-submit").click()
            _wait_id(driver, "flash-banner")
            completed = len(driver.find_elements(By.ID, "flash-banner")) > 0

        time.sleep(0.25)
        cookie = driver.get_cookie("kya_log_session")
        if cookie:
            session_id = cookie["value"]
    finally:
        driver.quit()

    return BotResult(
        framework="selenium",
        stealth=cfg.stealth,
        task_kind=spec.kind,
        completed=completed,
        session_id=session_id,
        details=details,
    )
