"""Plain-HTTP scripted bot using httpx (PLAN step 2.3)."""

from __future__ import annotations

import random
import re
from typing import Any

import httpx

from actors.bots.tasks import (
    BotResult,
    BotSettings,
    TaskSpec,
    coerce_settings,
    coerce_task,
    sleep_wait,
)

_BALANCE_RE = re.compile(r'id="account-balance"[^>]*>\s*([^<]+)<')


def _login(client: httpx.Client, username: str, password: str) -> httpx.Response:
    return client.post("/login", data={"username": username, "password": password})


def run(
    bank_url: str,
    task: TaskSpec | dict[str, Any] | str,
    settings: BotSettings | dict[str, Any] | None = None,
) -> BotResult:
    """Execute a scripted bot task over plain HTTP (no JavaScript)."""
    spec = coerce_task(task)
    cfg = coerce_settings(settings)
    rng = random.Random(cfg.seed)

    headers: dict[str, str] = {}
    if cfg.stealth:
        headers = {
            "User-Agent": cfg.resolved_user_agent("python-httpx/0.27"),
            "Accept-Language": cfg.language,
            "Referer": f"{bank_url.rstrip('/')}/",
        }
    elif cfg.user_agent:
        headers["User-Agent"] = cfg.user_agent

    details: dict[str, Any] = {}
    completed = False

    with httpx.Client(
        base_url=bank_url.rstrip("/"), follow_redirects=True, headers=headers, trust_env=False
    ) as c:
        if spec.kind == "credential_stuffing":
            attempts = []
            for uname, pwd in spec.credentials:
                resp = _login(c, uname, pwd)
                attempts.append({"username": uname, "status": resp.status_code})
                sleep_wait(rng, cfg)
            details["attempts"] = attempts
            completed = len(attempts) == len(spec.credentials)

        elif spec.kind == "balance_scraping":
            _login(c, spec.username, spec.password)
            sleep_wait(rng, cfg)
            dash = c.get("/")
            match = _BALANCE_RE.search(dash.text)
            details["balance"] = match.group(1).strip() if match else None
            completed = dash.status_code == 200 and details["balance"] is not None

        elif spec.kind == "fast_transfers":
            _login(c, spec.username, spec.password)
            sleep_wait(rng, cfg)
            statuses = []
            for _ in range(spec.repeat):
                resp = c.post(
                    "/transfer",
                    data={
                        "rail": spec.rail,
                        "saved_payee_id": "",
                        "manual_identifier": spec.payee_identifier,
                        "manual_ifsc": spec.payee_ifsc,
                        "manual_name": spec.payee_name,
                        "amount_inr": str(spec.amount_inr),
                        "note": spec.note,
                    },
                )
                statuses.append(resp.status_code)
                sleep_wait(rng, cfg)
            details["transfer_statuses"] = statuses
            completed = all(s == 200 for s in statuses)

        elif spec.kind == "signup_farm":
            created = []
            for idx in range(spec.signup_count):
                uname = f"{spec.signup_prefix}_{rng.randint(1000, 9999)}_{idx}"
                resp = c.post(
                    "/signup",
                    data={
                        "username": uname,
                        "display_name": f"Synthetic {uname}",
                        "password": spec.password,
                    },
                )
                created.append({"username": uname, "status": resp.status_code})
                sleep_wait(rng, cfg)
                if idx < spec.signup_count - 1:
                    c.post("/logout")
                    sleep_wait(rng, cfg)
            details["created"] = created
            completed = all(item["status"] == 200 for item in created)

        elif spec.kind == "mule_forwarding":
            _login(c, spec.username, spec.password)
            sleep_wait(rng, cfg)
            c.get("/requests")
            sleep_wait(rng, cfg)
            fwd = c.post(
                "/transfer",
                data={
                    "rail": "upi",
                    "saved_payee_id": "",
                    "manual_identifier": spec.mule_identifier,
                    "manual_ifsc": "",
                    "manual_name": "Mule Recipient",
                    "amount_inr": str(spec.mule_amount_inr),
                    "note": "Forwarding",
                },
            )
            details["forward_status"] = fwd.status_code
            completed = fwd.status_code == 200

        session_id = c.cookies.get("kya_log_session")

    return BotResult(
        framework="httpx",
        stealth=cfg.stealth,
        task_kind=spec.kind,
        completed=completed,
        session_id=session_id,
        details=details,
    )
