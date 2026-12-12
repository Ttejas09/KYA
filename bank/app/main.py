"""FastAPI application factory for the KYA mock bank (B1, B5, B11).

One middleware sees every request. For each one, in order:
0. a form posted from a page on another site, outside any live visit, is refused (403) and
   logged nowhere: a browser never sends the visit cookie with it, so it belongs to no visit;
1. it finds the visit (the kya_session cookie) the request belongs to;
2. if the request is an agent's (it carries a signature or a KYA-Mandate header), or the visit
   has already had one, the gateway checks its signature against the agent registry and logs an
   agent_identity event (PLAN 1.9, bank/gateway/). This happens before the route runs, so the
   event comes before the events the request itself causes, such as its page view or payment;
3. the route runs, unless a page on another site sent the form (then 403; see from_another_site);
   that only happens to a client that sends the visit cookie anyway, such as a script;
4. it logs the request as an api_call event, and ends the visit at logout.

One request skips all of that: the run orchestrator's POST /_control/finish with the right
token (PLAN 2.1). It ends every open visit and returns the bank's state, and it exists only
when KYA_BANK_CONTROL_TOKEN is set. Without the token the request goes through the steps above
like any other, and gets the same logged 404 as any unknown address, so a visitor can't tell
the door is there.
"""

from __future__ import annotations

import json
import os
import secrets
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import parse_qs

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from bank.app import display
from bank.app.clock import start_clock
from bank.app.logger import SessionLogger, hash_network, new_session_id, now_ms
from bank.app.routes import LOG_COOKIE, SESSION_COOKIE, router
from bank.app.store import BankStore, seed_store, state_as_seed
from bank.challenge import CHALLENGE_HEADER, DEFAULT_CHALLENGE_TTL_MS, EVENT_META_HEADER
from bank.gateway import (
    IdentityResult,
    NonceMemory,
    bank_authorities,
    check_agent_request,
    is_agent_request,
    received_request,
)
from bank.probes import PROBES_ENV, probe_response_event
from bank.stepup import post_observe
from common.agent_registry import REGISTRY_FILE, AgentRegistry, read_registry
from common.web_bot_auth import MAX_BODY_BYTES

APP_DIR = Path(__file__).resolve().parent
TELEMETRY_DIR = APP_DIR.parent / "telemetry"
_SKIP_API_LOG_PREFIXES = ("/static/", "/telemetry/", "/events", "/api/time")
CONTROL_TOKEN_ENV = "KYA_BANK_CONTROL_TOKEN"
FINISH_PATH = "/_control/finish"


def is_control_request(request: Request, control_token: str | None) -> bool:
    """True only for POST /_control/finish carrying `Authorization: Bearer <the token>`."""
    if not control_token or request.method != "POST" or request.scope["path"] != FINISH_PATH:
        return False
    sent = request.headers.get("authorization", "")
    return secrets.compare_digest(sent.encode(), f"Bearer {control_token}".encode())


def load_agent_registry(path: Path = REGISTRY_FILE) -> AgentRegistry:
    """The agent registry the gateway checks signatures against (PLAN 1.8, 1.9).

    A bank with no registry can't tell a genuine agent from a forger, so it refuses to start
    rather than run with an empty one, which would quietly log every agent as unknown_key.
    """
    try:
        return read_registry(path)
    except (OSError, ValueError) as error:
        raise RuntimeError(
            f"cannot load the agent registry {path}: {error}."
            " Run `python kya.py registry write` to rebuild it."
        ) from error


async def read_body_within_cap(request: Request) -> bytes | None:
    """The request's body, if the gateway may read it; None if it won't (PLAN 1.9 review).

    The gateway reads a body only when the request declares its length (Content-Length) and that
    length is at most MAX_BODY_BYTES. Otherwise anyone could make the bank hold an endless body
    in memory just by adding a Signature header (AGENTS.md invariant 11). No Content-Length and
    no Transfer-Encoding means no body (HTTP/1.1 framing, which uvicorn enforces).
    """
    if "transfer-encoding" in request.headers:
        return None  # chunked: no declared length to bound the read
    declared = request.headers.get("content-length")
    if declared is None:
        return b""
    if not declared.isdigit() or int(declared) > MAX_BODY_BYTES:
        return None
    return await request.body()  # Starlette keeps it, so the route can still read it


def _record_post_probe_responses(
    probe_session,
    logger_inst: SessionLogger,
    sid: str,
    path: str,
    content_type: str,
    body: bytes,
    customer_id: str | None,
) -> None:
    if probe_session is None:
        return
    if "application/x-www-form-urlencoded" in content_type.lower():
        form_data = parse_qs(body.decode("utf-8", errors="ignore"), keep_blank_values=True)
        hp_hit = any(
            any(val.strip() for val in form_data.get(hp_name, []))
            for hp_name in probe_session.honeypot_names
        )
        if hp_hit:
            hp_pid = probe_session.latest_probe_ids.get("honeypot_field", "pr-hp-0")
            if hp_pid not in probe_session.responded_probe_ids:
                probe_session.responded_probe_ids.add(hp_pid)
                logger_inst.append(
                    sid,
                    probe_response_event(
                        "honeypot_field", hp_pid, "filled", path, now_ms(), customer_id
                    ),
                )
        if path != "/logout":
            sh_pid = probe_session.latest_probe_ids.get("shifting_page_code")
            if sh_pid and sh_pid not in probe_session.responded_probe_ids:
                probe_session.responded_probe_ids.add(sh_pid)
                logger_inst.append(
                    sid,
                    probe_response_event(
                        "shifting_page_code", sh_pid, "adapted", path, now_ms(), customer_id
                    ),
                )


def from_another_site(request: Request) -> bool:
    """True when a browser sent this request from another site's page.

    Browsers put the sending page's origin in the Origin header of every POST. If it isn't the
    bank's own (scheme + Host), a page elsewhere, such as an attacker's, submitted a bank form.
    Scripts usually send no Origin at all, so they are not affected. A "null" origin (a
    sandboxed or local page) counts as another site.
    """
    origin = request.headers.get("origin")
    if origin is None:
        return False
    own = f"{request.scope.get('scheme', 'http')}://{request.headers.get('host', '')}"
    return origin.lower() != own.lower()


def create_app(
    store: BankStore | None = None,
    log_dir: Path | None = None,
    scorer_url: str | None = None,
    registry: AgentRegistry | None = None,
    authorities: frozenset[str] | None = None,
    control_token: str | None = None,
    probes_enabled: bool | None = None,
) -> FastAPI:
    """Build and configure the mock bank FastAPI app.

    registry defaults to data/state/agent_registry.json. authorities are the bank's own host
    names for checking signatures; by default they come from the socket each request arrived on.
    store defaults to the seed KYA_BANK_SEED names (else the demo seed), and the bank's clock
    starts at that seed's clock_start_ms. control_token (default: KYA_BANK_CONTROL_TOKEN) opens
    the orchestrator's door; with none, there is no door.
    """

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        yield
        # Finalize any active visits on server shutdown (B1).
        for sid in application.state.logger.active_sessions():
            events = application.state.logger.finalize(sid)
            post_observe(events, scorer_url=application.state.scorer_url)

    app = FastAPI(title="KYA Synthetic Bank", version="0.2.0", lifespan=lifespan)
    app.state.store = store if store is not None else seed_store()
    start_clock(app.state.store.clock_start_ms)
    if control_token is None:
        control_token = os.environ.get(CONTROL_TOKEN_ENV, "").strip() or None
    app.state.logger = SessionLogger(log_dir=log_dir)
    app.state.scorer_url = scorer_url
    app.state.challenge_ttl_ms = DEFAULT_CHALLENGE_TTL_MS
    app.state.probes_enabled = (
        probes_enabled if probes_enabled is not None else (os.environ.get(PROBES_ENV) == "1")
    )
    app.state.registry = registry if registry is not None else load_agent_registry()
    app.state.nonces = NonceMemory()  # nonces of verified signatures, until they expire
    app.state.authorities = authorities
    # Visits that have made an agent request. From then on every request in the visit gets an
    # agent_identity event, "absent" if unsigned, so the last check before a payment is always
    # the payment's own (found by the 1.9 review: an unsigned payment used to sit right after an
    # earlier request's "verified" and look covered by it).
    app.state.agent_visits = set()
    app.state.templates = Jinja2Templates(directory=str(APP_DIR / "templates"))
    # Filters for how money, dates and ids look on screen (display only; see display.py).
    display.register(app.state.templates.env)
    app.mount("/static", StaticFiles(directory=str(APP_DIR / "static")), name="static")
    app.mount("/telemetry", StaticFiles(directory=str(TELEMETRY_DIR)), name="telemetry")

    async def log_agent_identity(request: Request, sid: str, customer_id: str | None) -> None:
        """PLAN 1.9: check an agent request's signature and log what the gateway found."""
        # The scheme and path come from the request itself (the ASGI scope), never from the Host
        # header, which older Starlette versions build request.url from (found by the review).
        scheme = request.scope.get("scheme", "http")
        path = request.scope["path"]
        received = received_request(
            request.method,
            scheme,
            request.headers.raw,
            request.scope.get("raw_path") or path.encode("utf-8"),
            request.scope.get("query_string", b""),
        )
        if not is_agent_request(received) and sid not in app.state.agent_visits:
            return  # a person's browser or a plain script: nothing to check, no event
        app.state.agent_visits.add(sid)

        signed = "signature" in received.headers or "signature-input" in received.headers
        body = await read_body_within_cap(request) if signed else b""
        own = app.state.authorities or bank_authorities(request.scope.get("server"), scheme)
        if body is None:
            result = IdentityResult("failed", "malformed")  # a body the gateway won't read
        else:
            try:
                result = check_agent_request(
                    received,
                    body,
                    registry=app.state.registry,
                    nonces=app.state.nonces,
                    now_ms=now_ms(),
                    own_authorities=own,
                )
            except Exception:  # fail safe (invariant 4): an error is never "verified"
                result = IdentityResult("failed", "malformed")
        event: dict[str, object] = {
            "event_type": "agent_identity",
            "timestamp_ms": now_ms(),
            "page": path[:200] if path.startswith("/") else "/",
            "client": {
                "user_agent": request.headers.get("user-agent", "")[:512],
                "network_hash": hash_network(request.client.host if request.client else None),
            },
            "agent_identity": result.event_details(),
        }
        if customer_id:
            event["principal_id"] = customer_id
        if result.agent_id:
            event["agent_id"] = result.agent_id  # only a verified signature names its agent
        app.state.logger.append(sid, event)

    @app.middleware("http")
    async def log_api_calls(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        path = request.scope["path"]  # the path that is routed, never one built from Host
        existing_sid = request.cookies.get(LOG_COOKIE)
        logger_inst: SessionLogger = app.state.logger

        if is_control_request(request, control_token):
            # The orchestrator's end of a run: end every open visit exactly as a shutdown would
            # (sorted logs, sent to /observe), then hand back the bank's state. Logged nowhere.
            for sid in logger_inst.active_sessions():
                finished = logger_inst.finalize(sid)
                app.state.agent_visits.discard(sid)
                app.state.store.probe_states.pop(sid, None)
                post_observe(finished, scorer_url=app.state.scorer_url)
            return JSONResponse(state_as_seed(app.state.store))

        # The attack brief tells its author "the bank ignores forms submitted from other sites",
        # so a form posted from an outside page never reaches a route.
        refused = request.method not in ("GET", "HEAD", "OPTIONS") and from_another_site(request)
        live_visit = (
            existing_sid is not None
            and existing_sid in logger_inst.active_sessions()
            and not logger_inst.is_expired(existing_sid)
        )
        if refused and not live_visit:
            # A browser never sends the visit cookie (SameSite=Lax) with a form from another
            # site, so this attempt belongs to no visit. Logging it would open a stray visit of
            # one event with no customer, and attack pages post forms more often than their
            # twins, so stray visits would follow the label (1.10 review). Log nothing.
            return PlainTextResponse("Forms sent from other sites are ignored.", 403)

        set_cookie = False
        if not existing_sid or logger_inst.is_expired(existing_sid):
            if existing_sid and existing_sid in logger_inst.active_sessions():
                finished = logger_inst.finalize(existing_sid)
                app.state.agent_visits.discard(existing_sid)
                app.state.store.probe_states.pop(existing_sid, None)
                post_observe(finished, scorer_url=app.state.scorer_url)
            sid = new_session_id()
            set_cookie = True
        else:
            sid = existing_sid

        request.state.log_session_id = sid
        request.state.end_visit = False
        request.state.event_provenance = []
        request.state.agent_challenge_header = None

        token = request.cookies.get(SESSION_COOKIE)
        customer_id = app.state.store.sessions.get(token) if token else None
        if not path.startswith(_SKIP_API_LOG_PREFIXES):
            await log_agent_identity(request, sid, customer_id)

        t0 = time.perf_counter()
        if refused:
            # Only a client that sends the visit cookie anyway (a script, a test client) gets
            # here: the attempt is logged into that visit as an api_call with status 403.
            response = PlainTextResponse("Forms sent from other sites are ignored.", 403)
        else:
            if (
                app.state.probes_enabled
                and request.method == "POST"
                and not path.startswith(_SKIP_API_LOG_PREFIXES)
            ):
                _record_post_probe_responses(
                    app.state.store.probe_states.get(sid),
                    logger_inst,
                    sid,
                    path,
                    request.headers.get("content-type", ""),
                    await request.body(),
                    customer_id,
                )
            response = await call_next(request)
        duration_ms = round((time.perf_counter() - t0) * 1000, 2)

        if not path.startswith(_SKIP_API_LOG_PREFIXES):
            cid = app.state.store.sessions.get(token) if token else None
            ua = request.headers.get("user-agent", "")[:512]
            client_host = request.client.host if request.client else "unknown"
            event: dict[str, object] = {
                "event_type": "api_call",
                "timestamp_ms": now_ms(),
                "page": path[:200] if path.startswith("/") else "/",
                "client": {
                    "user_agent": ua,
                    "network_hash": hash_network(client_host),
                },
                "api_call": {
                    "method": request.method,
                    "path": path[:200],
                    "status": response.status_code,
                    "duration_ms": duration_ms,
                },
            }
            if cid:
                event["principal_id"] = cid
            logger_inst.append(sid, event)

        if getattr(request.state, "event_provenance", None):
            response.headers[EVENT_META_HEADER] = json.dumps(
                request.state.event_provenance, separators=(",", ":")
            )
        if getattr(request.state, "agent_challenge_header", None):
            response.headers[CHALLENGE_HEADER] = request.state.agent_challenge_header

        if getattr(request.state, "end_visit", False):
            finished = logger_inst.finalize(sid)
            app.state.agent_visits.discard(sid)
            app.state.store.probe_states.pop(sid, None)
            post_observe(finished, scorer_url=app.state.scorer_url)
            response.delete_cookie(LOG_COOKIE)
        elif set_cookie and not path.startswith(_SKIP_API_LOG_PREFIXES):
            response.set_cookie(LOG_COOKIE, sid, httponly=False, samesite="lax")

        return response

    app.include_router(router)
    return app


app = create_app()
