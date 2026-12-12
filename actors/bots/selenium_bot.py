"""Selenium scripted bot (naive and stealth via config only, PLAN 2.3, K2–K8)."""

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

from actors.bots.mimicry import BotMimicry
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


def _element_box(driver: webdriver.Chrome, elem) -> dict[str, float]:
    driver.execute_script(
        "arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});", elem
    )
    return driver.execute_script(
        "var r = arguments[0].getBoundingClientRect();"
        "return {x: r.left, y: r.top, width: r.width, height: r.height};",
        elem,
    )


def _click(driver: webdriver.Chrome, elem_id: str, mimicry: BotMimicry | None) -> None:
    el = driver.find_element(By.ID, elem_id)
    if mimicry is None:
        el.click()
        return
    mimicry.note_url(driver.current_url)
    box = _element_box(driver, el)
    mimicry.click_box(box["x"], box["y"], box["width"], box["height"])


def _fill(driver: webdriver.Chrome, elem_id: str, text: str, mimicry: BotMimicry | None) -> None:
    el = driver.find_element(By.ID, elem_id)
    if mimicry is None:
        el.send_keys(text)
        return
    mimicry.note_url(driver.current_url)
    if el.get_attribute("value"):
        el.clear()
    box = _element_box(driver, el)
    mimicry.fill_box(box["x"], box["y"], box["width"], box["height"], text)


def _ensure_local_no_proxy() -> None:
    for key in ("NO_PROXY", "no_proxy"):
        existing = os.environ.get(key, "")
        parts = [p.strip() for p in existing.split(",") if p.strip()]
        for host in ("127.0.0.1", "localhost"):
            if host not in parts:
                parts.append(host)
        os.environ[key] = ",".join(parts)


def _build_driver(cfg: BotSettings, width: int, height: int) -> webdriver.Chrome:
    _ensure_local_no_proxy()
    opts = Options()
    if cfg.headless:
        opts.add_argument("--headless=new")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--no-proxy-server")
    opts.add_argument(f"--window-size={width},{height}")

    if cfg.stealth:
        opts.add_argument("--disable-blink-features=AutomationControlled")
        opts.add_argument(f"--lang={cfg.language}")
        opts.add_experimental_option("excludeSwitches", ["enable-automation"])
        opts.add_experimental_option("useAutomationExtension", False)
    elif cfg.user_agent:
        opts.add_argument(f"--user-agent={cfg.user_agent}")

    driver = webdriver.Chrome(options=opts)
    if cfg.stealth:
        # The real browser version is only known once Chrome is running, so the user agent is
        # set now rather than as a launch flag. It names the version Chrome really is.
        version = str(driver.capabilities.get("browserVersion") or "131.0.0.0")
        driver.execute_cdp_cmd(
            "Emulation.setUserAgentOverride",
            {"userAgent": cfg.resolved_user_agent("Selenium", browser_version=version)},
        )
        # navigator.webdriver is left alone: the AutomationControlled flag makes it false, as in
        # a person's Chrome. Redefining it as undefined would itself give the bot away.
        driver.execute_cdp_cmd("Emulation.setTimezoneOverride", {"timezoneId": cfg.timezone})
        driver.execute_cdp_cmd(
            "Network.setExtraHTTPHeaders",
            {"headers": {"Accept-Language": cfg.language}},
        )
    return driver


def _collect_sid(driver: webdriver.Chrome, session_ids: list[str]) -> None:
    cookie = driver.get_cookie("kya_session")
    if cookie:
        sid = cookie["value"]
        if sid and (not session_ids or session_ids[-1] != sid):
            session_ids.append(sid)


def _submit_login(
    driver: webdriver.Chrome,
    base: str,
    username: str,
    password: str,
    rng: random.Random,
    cfg: BotSettings,
    mimicry: BotMimicry | None,
) -> bool:
    if not driver.current_url.startswith(f"{base}/login"):
        driver.get(f"{base}/login")
        if mimicry is not None:
            mimicry.note_url(driver.current_url)
    if mimicry is None:
        sleep_wait(rng, cfg)
    _fill(driver, "login-username", username, mimicry)
    if mimicry is None:
        sleep_wait(rng, cfg)
    _fill(driver, "login-password", password, mimicry)
    if mimicry is None:
        sleep_wait(rng, cfg)
    old_page = driver.find_element(By.TAG_NAME, "html")
    _click(driver, "login-submit", mimicry)
    # After a failed login the page we are leaving already shows an error banner, so first wait
    # for it to be replaced; otherwise the next attempt can start typing into a page that is
    # mid-navigation (the race that made credential stuffing fail now and then).
    WebDriverWait(driver, 5.0).until(EC.staleness_of(old_page))
    WebDriverWait(driver, 5.0).until(
        EC.any_of(
            EC.presence_of_element_located((By.ID, "account-balance")),
            EC.presence_of_element_located((By.ID, "error-banner")),
        )
    )
    return len(driver.find_elements(By.ID, "account-balance")) > 0


def run(
    bank_url: str,
    task: TaskSpec | dict[str, Any] | str,
    settings: BotSettings | dict[str, Any] | None = None,
) -> BotResult:
    """Execute a scripted bot task using Selenium Chrome."""
    spec = coerce_task(task)
    cfg = coerce_settings(settings)
    cfg.validate_mimicry()
    rng = random.Random(cfg.seed)
    base = bank_url.rstrip("/")

    width, height = cfg.resolved_viewport(rng)
    details: dict[str, Any] = {}
    session_ids: list[str] = []
    completed = False
    driver: webdriver.Chrome | None = None

    try:
        driver = _build_driver(cfg, width, height)
        mimicry: BotMimicry | None = None
        if cfg.mimicry_level > 0:
            delay_scale = 0.05 if cfg.max_wait_s <= 0.02 else 1.0
            mimicry = BotMimicry(
                driver.execute_cdp_cmd,
                cfg.mimicry_level,
                random.Random(f"mimicry:{cfg.seed}"),
                delay_scale=delay_scale,
            )

        if spec.kind == "credential_stuffing":
            attempts = []
            for uname, pwd in spec.credentials:
                succeeded = _submit_login(driver, base, uname, pwd, rng, cfg, mimicry)
                _collect_sid(driver, session_ids)
                attempts.append({"username": uname, "succeeded": succeeded})
                if succeeded:
                    bal = driver.find_element(By.ID, "account-balance").text
                    details["balance"] = parse_balance_inr(bal)
                    break
                if mimicry is None:
                    sleep_wait(rng, cfg)
            details["attempts"] = attempts
            completed = len(attempts) > 0

        elif spec.kind == "balance_scraping":
            if _submit_login(driver, base, spec.username, spec.password, rng, cfg, mimicry):
                _collect_sid(driver, session_ids)
                balances: list[float | None] = []
                for _ in range(spec.scrape_count):
                    driver.get(f"{base}/")
                    if mimicry is not None:
                        mimicry.note_url(driver.current_url)
                    _collect_sid(driver, session_ids)
                    els = driver.find_elements(By.ID, "account-balance")
                    balances.append(parse_balance_inr(els[0].text) if els else None)
                    sleep_wait(rng, cfg)
                details["reads"] = len(balances)
                details["last_balance"] = balances[-1] if balances else None
                completed = len(balances) == spec.scrape_count and all(
                    b is not None for b in balances
                )

        elif spec.kind == "mule_forwarding":
            if _submit_login(driver, base, spec.username, spec.password, rng, cfg, mimicry):
                _collect_sid(driver, session_ids)
                balance = parse_balance_inr(driver.find_element(By.ID, "account-balance").text)
                if balance is not None and balance > spec.remainder_inr:
                    send_amt = round(balance - spec.remainder_inr, 2)
                    if mimicry is None:
                        sleep_wait(rng, cfg)
                    driver.get(f"{base}/transfer")
                    if mimicry is not None:
                        mimicry.note_url(driver.current_url)
                    else:
                        sleep_wait(rng, cfg)
                    Select(driver.find_element(By.ID, "transfer-rail")).select_by_value(spec.rail)
                    _fill(driver, "transfer-manual-identifier", spec.payee_identifier, mimicry)
                    if spec.rail == "generic" and spec.payee_ifsc:
                        _fill(driver, "transfer-manual-ifsc", spec.payee_ifsc, mimicry)
                    _fill(driver, "transfer-manual-name", spec.payee_name, mimicry)
                    _fill(driver, "transfer-amount", str(send_amt), mimicry)
                    _fill(driver, "transfer-note", spec.note, mimicry)
                    if mimicry is None:
                        sleep_wait(rng, cfg)
                    _click(driver, "transfer-submit", mimicry)
                    WebDriverWait(driver, 5.0).until(
                        EC.presence_of_element_located((By.ID, "flash-banner"))
                    )
                    details["forwarded_amount"] = send_amt
                    completed = len(driver.find_elements(By.ID, "flash-banner")) > 0

        elif spec.kind == "signup_farm":
            created = []
            for idx in range(spec.signup_count):
                uname, display_name = generate_synthetic_identity(rng, spec.signup_prefix, idx)
                driver.get(f"{base}/signup")
                if mimicry is not None:
                    mimicry.note_url(driver.current_url)
                _collect_sid(driver, session_ids)
                if mimicry is None:
                    sleep_wait(rng, cfg)
                _fill(driver, "signup-username", uname, mimicry)
                _fill(driver, "signup-display-name", display_name, mimicry)
                _fill(driver, "signup-password", spec.password, mimicry)
                if mimicry is None:
                    sleep_wait(rng, cfg)
                _click(driver, "signup-submit", mimicry)
                WebDriverWait(driver, 5.0).until(
                    EC.presence_of_element_located((By.ID, "account-balance"))
                )
                _collect_sid(driver, session_ids)
                created.append(uname)
                if mimicry is None:
                    sleep_wait(rng, cfg)
                _click(driver, "nav-logout", mimicry)
                WebDriverWait(driver, 5.0).until(
                    EC.presence_of_element_located((By.ID, "logout-session-id"))
                )
            details["created"] = created
            completed = len(created) == spec.signup_count

        time.sleep(0.2)
        if spec.kind != "signup_farm":
            _collect_sid(driver, session_ids)
    except Exception as exc:
        details["error"] = str(exc)
        completed = False
    finally:
        if driver is not None:
            driver.quit()

    return BotResult(
        framework="selenium",
        stealth=cfg.stealth,
        task_kind=spec.kind,
        typology=TYPOLOGY_FOR_TASK[spec.kind],
        mimicry_level=cfg.mimicry_level,
        completed=completed,
        session_ids=session_ids,
        details=details,
    )
