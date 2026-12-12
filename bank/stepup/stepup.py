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
