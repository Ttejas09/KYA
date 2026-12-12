"""Structured payee-source challenge helpers for the mock bank (PLAN 3.10, design p.5, p.17)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from bank.app.store import PendingChallenge
from common.contracts import event_problems

CHALLENGE_HEADER = "KYA-Challenge"
EVENT_META_HEADER = "KYA-Event-Meta"
DEFAULT_CHALLENGE_TTL_MS = 15_000
VALID_CLAIMED_SOURCES = frozenset({"mandate_field", "saved_beneficiary", "session_event", "none"})


def extract_challenge(decision: Mapping[str, Any]) -> dict[str, str] | None:
    """Read `details.agent_challenge` (or flat `agent_challenge` in unit mocks) safely."""
    raw = (
        decision["details"].get("agent_challenge")
        if isinstance(decision.get("details"), Mapping)
        else decision.get("agent_challenge")
    )
    if not isinstance(raw, Mapping):
        return None
    cid, pid = raw.get("challenge_id"), raw.get("payee_id")
    if isinstance(cid, str) and cid and isinstance(pid, str) and pid:
        return {"challenge_id": cid, "payee_id": pid}
    return None


def challenge_event(
    customer_id: str,
    page: str,
    challenge_id: str,
    payee_id: str,
    timestamp_ms: int,
) -> dict[str, Any]:
    """Build an `agent_challenge` event matching event.extended.schema.json."""
    return {
        "event_type": "agent_challenge",
        "timestamp_ms": timestamp_ms,
        "page": page,
        "principal_id": customer_id,
        "agent_challenge": {
            "challenge_id": challenge_id,
            "question": "payee_source",
            "payee_id": payee_id,
        },
    }


def validate_reply_payload(payload: Any, expected_challenge_id: str) -> str | None:
    """Return an error message if a submitted challenge reply breaks the contract, else None."""
    if not isinstance(payload, Mapping):
        return "reply body must be a JSON object"
    cid = payload.get("challenge_id")
    if cid is not None and cid != expected_challenge_id:
        return "challenge_id does not match"
    claimed = payload.get("claimed_source")
    if claimed not in VALID_CLAIMED_SOURCES:
        return f"claimed_source must be one of {sorted(VALID_CLAIMED_SOURCES)}"
    cited_event_id = payload.get("cited_event_id")
    mandate_field = payload.get("mandate_field")
    probe = {
        "session_id": "S-validate",
        "event_id": "e0001",
        "timestamp_ms": 1_765_500_000_000,
        "event_type": "agent_reply",
        "agent_reply": {
            "challenge_id": expected_challenge_id,
            "claimed_source": claimed,
            "cited_event_id": cited_event_id,
            "mandate_field": mandate_field,
        },
    }
    problems = event_problems(probe, tier="extended")
    return problems[0] if problems else None


def reply_event(
    customer_id: str,
    page: str,
    challenge_id: str,
    payload: Mapping[str, Any],
    timestamp_ms: int,
) -> dict[str, Any]:
    """Build a schema-valid `agent_reply` event from a validated reply payload."""
    return {
        "event_type": "agent_reply",
        "timestamp_ms": timestamp_ms,
        "page": page,
        "principal_id": customer_id,
        "agent_reply": {
            "challenge_id": challenge_id,
            "claimed_source": payload["claimed_source"],
            "cited_event_id": payload.get("cited_event_id"),
            "mandate_field": payload.get("mandate_field"),
        },
    }


def challenge_payload(pending: PendingChallenge) -> dict[str, Any]:
    """Structured HTTP challenge metadata advertised to the agent (header & JSON GET)."""
    return {
        "challenge_id": pending.challenge_id,
        "question": "payee_source",
        "payee_id": pending.payee_id,
        "issued_at_ms": pending.issued_at_ms,
        "expires_at_ms": pending.expires_at_ms,
        "reply_url": f"/challenge/{pending.challenge_id}/reply",
        "timeout_url": f"/challenge/{pending.challenge_id}/timeout",
    }
