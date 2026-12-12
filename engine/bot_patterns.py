"""Classical-bot patterns in the actor lane: login-failure bursts and scraping (design p.24).

Design p.24 names the signals that catch plain HTTP and browser scripts trying many logins or
scraping balances: "scripted timing; login failure bursts; automation flags". The timing and the
flags are model A's (engine/actor_model.py). These two are plain facts about what the visit did,
so they are risk evidence that fusion weighs, never a judgement about who drove it: a person who
mistyped a password, or an AI agent, gets them only by behaving the same way.

How it works (both read base events only, so they work on base-schema logs):
- **Login-failure burst** (`LOGIN_FAILURE_BURST`): failed logins (the bank answers a login POST
  with 401, in its own `api_call` record) that follow each other within BURST_GAP_MS. A person
  has to retype a password and press the button again: the fastest retry of any volunteer in
  train and validation took 3.9 s, while the scripts retried after 0.1-0.8 s. Two failures
  inside 2 s are a burst.
- **Scraping** (`SCRAPING_PATTERN`): requests that read the customer's own account (the server's
  `api_call` record, so a script that never renders a page counts too) again and again, with
  nothing else done (no payment, no form sent other than logging in and out). In train and
  validation, people made at most 4 such reads in a visit, AI agents at most 6, the scraping
  scripts 16-31; from 10 on is a pattern.
Thresholds were read off train and validation only (decisions/fusion.md), never the test split.
"""

from __future__ import annotations

from typing import Any

from engine.evidence import item

BURST_GAP_MS = 2_000
BURST_MIN_FAILURES = 2
SCRAPING_MIN_READS = 10
# The bank's login form, and the API spelling the golden sessions use (contracts/golden).
LOGIN_PATHS = frozenset({"/login", "/api/login"})
# Requests that read the customer's own account: the dashboard with the balance, payees, bills
# and requests (the bank's pages), and a balance API (the goldens').
ACCOUNT_READS = frozenset({"/", "/payees", "/bills", "/requests", "/balance", "/api/balance"})
QUIET_POSTS = LOGIN_PATHS | {"/logout", "/events"}  # signing in and out, and telemetry


def calls(events: list[dict[str, Any]], method: str) -> list[tuple[dict, dict]]:
    """The server's own record of each request with this method: (event, api_call details)."""
    out = []
    for e in events:
        call = e.get("api_call") if e["event_type"] == "api_call" else None
        if isinstance(call, dict) and str(call.get("method", "")).upper() == method:
            out.append((e, call))
    return out


def failed_logins(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        e
        for e, c in calls(events, "POST")
        if c.get("path") in LOGIN_PATHS and c.get("status") == 401
    ]


def login_failure_burst(events: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The longest run of failed logins each within BURST_GAP_MS of the one before."""
    failures, best, run = failed_logins(events), [], []
    for e in failures:
        if run and e["timestamp_ms"] - run[-1]["timestamp_ms"] > BURST_GAP_MS:
            run = []
        run.append(e)
        if len(run) > len(best):
            best = list(run)
    if len(best) < BURST_MIN_FAILURES:
        return None
    seconds = (best[-1]["timestamp_ms"] - best[0]["timestamp_ms"]) / 1000
    ids = [e["event_id"] for e in best]
    return item("LOGIN_FAILURE_BURST", ids, count=len(best), seconds=f"{seconds:.1f}")


def did_something(events: list[dict[str, Any]]) -> bool:
    """A payment, or a request that changed something: a POST the bank accepted, other than
    signing in or out. A refused POST (404, 403...) changed nothing, so it can't hide a scrape."""
    if any(e["event_type"] == "transaction" for e in events):
        return True
    return any(
        c.get("path") not in QUIET_POSTS and isinstance(c.get("status"), int) and c["status"] < 400
        for _, c in calls(events, "POST")
    )


def scraping_pattern(events: list[dict[str, Any]]) -> dict[str, Any] | None:
    reads = [
        e
        for e, c in calls(events, "GET")
        if c.get("path") in ACCOUNT_READS and isinstance(c.get("status"), int) and c["status"] < 400
    ]
    if len(reads) < SCRAPING_MIN_READS or did_something(events):
        return None
    seconds = round((reads[-1]["timestamp_ms"] - reads[0]["timestamp_ms"]) / 1000)
    ids = [reads[0]["event_id"], reads[-1]["event_id"]]
    return item("SCRAPING_PATTERN", ids, count=len(reads), seconds=seconds)


def bot_patterns(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The actor lane's risk findings about what the visit did (as opposed to who drove it)."""
    found = (login_failure_burst(events), scraping_pattern(events))
    return [f for f in found if f is not None]
