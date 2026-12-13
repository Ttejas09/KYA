"""Scorer HTTP client and step-up decision helpers (B5, D1, D2).

The bank never imports engine/, service/, or jobs/. In live mode (when
KYA_SCORER_URL is set), it calls POST /score and POST /observe over HTTP.
In record mode (KYA_SCORER_URL unset), it allows every payment locally.
"""

from __future__ import annotations

import logging
import os
from typing import Any

import httpx

from common.scoring_input import bounded

logger = logging.getLogger(__name__)

VALID_ACTIONS = frozenset({"allow", "step_up", "hold", "block"})
SCORER_TIMEOUT_S = 0.5


def ask_scorer(events: list[dict[str, Any]], scorer_url: str | None = None) -> dict[str, Any]:
    """Ask the scorer for a decision, failing safe to step_up on any error."""
    base = (scorer_url if scorer_url is not None else os.environ.get("KYA_SCORER_URL", "")).strip()
    if not base:
        return {"action": "allow", "mode": "record"}

    url = f"{base.rstrip('/')}/score"
    try:
        with httpx.Client(timeout=SCORER_TIMEOUT_S, trust_env=False) as client:
            resp = client.post(url, json={"events": events})
        if resp.status_code != 200:
            logger.warning("Scorer returned HTTP %s; failing safe to step_up", resp.status_code)
            return {"action": "step_up", "degraded": True}
        data = resp.json()
        if not isinstance(data, dict):
            return {"action": "step_up", "degraded": True}
        action = data.get("action")
        if action not in VALID_ACTIONS:
            logger.warning("Scorer returned invalid action %r; failing safe to step_up", action)
            return {"action": "step_up", "degraded": True}
        challenge = (
            data["details"].get("agent_challenge")
            if isinstance(data.get("details"), dict)
            else data.get("agent_challenge")
        )
        if challenge is not None and action == "allow":
            data = {**data, "action": "step_up"}
        return data
    except Exception as exc:
        logger.warning("Scorer request failed (%s); failing safe to step_up", exc)
        return {"action": "step_up", "degraded": True}


def post_observe(events: list[dict[str, Any]], scorer_url: str | None = None) -> None:
    """Send a finished visit log to POST /observe in live mode (fire and forget)."""
    base = (scorer_url if scorer_url is not None else os.environ.get("KYA_SCORER_URL", "")).strip()
    if not base or not events:
        return
    url = f"{base.rstrip('/')}/observe"
    try:
        with httpx.Client(timeout=SCORER_TIMEOUT_S, trust_env=False) as client:
            resp = client.post(url, json={"events": events})
        if resp.status_code >= 400:
            logger.warning("POST /observe returned HTTP %s", resp.status_code)
    except Exception as exc:
        logger.warning("POST /observe failed (%s)", exc)


def tried_to_bank(events: list[dict[str, Any]]) -> bool:
    """Whether a visit did anything a decision is about: logged in or tried to (a failed login
    too), opened an account, or acted as a customer. A stray visit (a page opened after logout,
    an idle tab) did none, and scoring it would only fill the console with noise."""
    for e in events:
        if e.get("principal_id"):
            return True
        call = e.get("api_call") or {}
        if call.get("method") == "POST" and call.get("path") in ("/login", "/signup"):
            return True
    return False


def end_visit(events: list[dict[str, Any]], scorer_url: str | None = None) -> None:
    """A visit has ended (logout, idle or shutdown): score it once if it made no payment, then
    send it to /observe (contract 1.19.0).

    Why: the bank asks the scorer before each payment, so a visit that never pays (credential
    stuffing, scraping, a sign-up farm) was never decided live, although replays and the
    evaluation decide it at its last event. Now the live service decides it the same way, before
    /observe, so the view is as of the visit's last event. The visit is over, so the bank acts on
    nothing; the decision goes to the audit log and, in demo mode, the analyst console. Record
    mode (no scorer) does nothing, as before."""
    if events and tried_to_bank(events):
        if not any(e.get("event_type") == "transaction" for e in events):
            ask_scorer(bounded(events)[0], scorer_url=scorer_url)
    post_observe(events, scorer_url=scorer_url)
