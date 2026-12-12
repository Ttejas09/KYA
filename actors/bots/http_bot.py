"""Plain-HTTP scripted bot using httpx (PLAN step 2.3, K2–K8)."""

from __future__ import annotations

import random
import re
from typing import Any

import httpx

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

_BALANCE_RE = re.compile(r'id="account-balance"[^>]*>\s*([^<]+)<')


def _collect_sid(client: httpx.Client, session_ids: list[str]) -> None:
    sid = client.cookies.get("kya_session")
    if sid and (not session_ids or session_ids[-1] != sid):
        session_ids.append(sid)


def run(
    bank_url: str,
    task: TaskSpec | dict[str, Any] | str,
    settings: BotSettings | dict[str, Any] | None = None,
) -> BotResult:
    """Execute a scripted bot task over plain HTTP (no JavaScript)."""
    spec = coerce_task(task)
    cfg = coerce_settings(settings)
    cfg.validate_mimicry("httpx")
    rng = random.Random(cfg.seed)

    headers: dict[str, str] = {}
    if cfg.stealth:
        headers = {
            "User-Agent": cfg.resolved_user_agent(f"python-httpx/{httpx.__version__}"),
            "Accept-Language": cfg.language,
            "Referer": f"{bank_url.rstrip('/')}/",
        }
    elif cfg.user_agent:
        headers["User-Agent"] = cfg.user_agent

    details: dict[str, Any] = {}
    session_ids: list[str] = []
    completed = False

    try:
        with httpx.Client(
            base_url=bank_url.rstrip("/"), follow_redirects=True, headers=headers, trust_env=False
        ) as c:
            if spec.kind == "credential_stuffing":
                attempts = []
                for uname, pwd in spec.credentials:
                    resp = c.post("/login", data={"username": uname, "password": pwd})
                    _collect_sid(c, session_ids)
                    succeeded = 'id="account-balance"' in resp.text
                    attempts.append({"username": uname, "succeeded": succeeded})
                    if succeeded:
                        # Read the balance box itself: the first number on the whole page
                        # is some other figure.
                        match = _BALANCE_RE.search(resp.text)
                        details["balance"] = parse_balance_inr(match.group(1)) if match else None
                        break
                    sleep_wait(rng, cfg)
                details["attempts"] = attempts
                completed = len(attempts) > 0

            elif spec.kind == "balance_scraping":
                c.post("/login", data={"username": spec.username, "password": spec.password})
                _collect_sid(c, session_ids)
                balances: list[float | None] = []
                for _ in range(spec.scrape_count):
                    dash = c.get("/")
                    _collect_sid(c, session_ids)
                    match = _BALANCE_RE.search(dash.text)
                    balances.append(parse_balance_inr(match.group(1)) if match else None)
                    sleep_wait(rng, cfg)
                details["reads"] = len(balances)
                details["last_balance"] = balances[-1] if balances else None
                completed = len(balances) == spec.scrape_count and all(
                    b is not None for b in balances
                )

            elif spec.kind == "mule_forwarding":
                dash = c.post("/login", data={"username": spec.username, "password": spec.password})
                _collect_sid(c, session_ids)
                match = _BALANCE_RE.search(dash.text)
                balance = parse_balance_inr(match.group(1)) if match else None
                if balance is not None and balance > spec.remainder_inr:
                    send_amt = round(balance - spec.remainder_inr, 2)
                    sleep_wait(rng, cfg)
                    fwd = c.post(
                        "/transfer",
                        data={
                            "rail": spec.rail,
                            "saved_payee_id": "",
                            "manual_identifier": spec.payee_identifier,
                            "manual_ifsc": spec.payee_ifsc,
                            "manual_name": spec.payee_name,
                            "amount_inr": str(send_amt),
                            "note": spec.note,
                        },
                    )
                    _collect_sid(c, session_ids)
                    details["forwarded_amount"] = send_amt
                    completed = fwd.status_code == 200 and 'id="flash-banner"' in fwd.text

            elif spec.kind == "signup_farm":
                created = []
                for idx in range(spec.signup_count):
                    uname, display_name = generate_synthetic_identity(rng, spec.signup_prefix, idx)
                    c.get("/signup")
                    _collect_sid(c, session_ids)
                    sleep_wait(rng, cfg)
                    resp = c.post(
                        "/signup",
                        data={
                            "username": uname,
                            "display_name": display_name,
                            "password": spec.password,
                        },
                    )
                    _collect_sid(c, session_ids)
                    created.append({"username": uname, "status": resp.status_code})
                    sleep_wait(rng, cfg)
                    c.post("/logout")
                    c.cookies.clear()
                details["created"] = created
                completed = len(created) == spec.signup_count and all(
                    item["status"] == 200 for item in created
                )
    except Exception as exc:
        details["error"] = str(exc)
        completed = False

    return BotResult(
        framework="httpx",
        stealth=cfg.stealth,
        task_kind=spec.kind,
        typology=TYPOLOGY_FOR_TASK[spec.kind],
        mimicry_level=cfg.mimicry_level,
        completed=completed,
        session_ids=session_ids,
        details=details,
    )
