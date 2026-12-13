"""A visit that ends without a payment is scored once at its end (contract 1.19.0).

Why it matters: credential stuffing, scraping and sign-up farms never pay, so before this the
live scorer never decided them, though the evaluation does (at the visit's last event).
"""

from __future__ import annotations

from typing import Any

from bank.stepup import stepup


def visit(*events: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"event_type": "page_view", "timestamp_ms": 1, "page": "/login"}, *events]


FAILED_LOGIN = {"event_type": "api_call", "api_call": {"method": "POST", "path": "/login"}}
SIGNUP = {"event_type": "api_call", "api_call": {"method": "POST", "path": "/signup"}}
AS_CUSTOMER = {"event_type": "page_view", "page": "/balance", "principal_id": "C1001"}
PAYMENT = {"event_type": "transaction", "principal_id": "C1001"}


def calls(monkeypatch) -> list[str]:
    """Record which endpoints the bank would call, in order, without a scorer."""
    seen: list[str] = []
    monkeypatch.setattr(stepup, "ask_scorer", lambda events, scorer_url=None: seen.append("score"))
    monkeypatch.setattr(
        stepup, "post_observe", lambda events, scorer_url=None: seen.append("observe")
    )
    return seen


def test_a_visit_without_a_payment_is_scored_then_observed(monkeypatch):
    for event in (FAILED_LOGIN, SIGNUP, AS_CUSTOMER):
        seen = calls(monkeypatch)
        stepup.end_visit(visit(event), scorer_url="http://scorer")
        assert seen == ["score", "observe"]  # decided before the store learns of it


def test_a_visit_with_a_payment_was_already_decided(monkeypatch):
    seen = calls(monkeypatch)
    stepup.end_visit(visit(AS_CUSTOMER, PAYMENT), scorer_url="http://scorer")
    assert seen == ["observe"]


def test_a_stray_visit_is_only_observed(monkeypatch):
    seen = calls(monkeypatch)
    stepup.end_visit(visit({"event_type": "mouse_move"}), scorer_url="http://scorer")
    assert seen == ["observe"]


def test_record_mode_calls_nothing(monkeypatch):
    sent: list[str] = []
    monkeypatch.setattr(stepup.httpx, "Client", lambda **kw: sent.append("http"))
    monkeypatch.delenv("KYA_SCORER_URL", raising=False)
    stepup.end_visit(visit(FAILED_LOGIN), scorer_url="")
    assert sent == []
