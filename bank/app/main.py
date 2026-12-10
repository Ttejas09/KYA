"""FastAPI application factory for the KYA mock bank (B1, B5, B11).

One middleware sees every request. For each one, in order:
1. it finds the visit (the kya_session cookie) the request belongs to;
2. if the request is an agent's (it carries a signature or a KYA-Mandate header), the gateway
   checks its signature against the agent registry and logs an agent_identity event (PLAN 1.9,
   bank/gateway/). This happens before the route runs, so the event comes before the events the
   request itself causes, such as its page view or payment;
3. the route runs;
4. it logs the request as an api_call event, and ends the visit at logout.
"""

from __future__ import annotations

import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from bank.app import display
from bank.app.logger import SessionLogger, hash_network, new_session_id, now_ms
from bank.app.routes import LOG_COOKIE, SESSION_COOKIE, router
from bank.app.store import BankStore, seed_store
from bank.gateway import (
    IdentityResult,
    NonceMemory,
    bank_authorities,
    check_agent_request,
    is_agent_request,
    received_request,
)
from bank.stepup import post_observe
from common.agent_registry import REGISTRY_FILE, AgentRegistry, read_registry

APP_DIR = Path(__file__).resolve().parent
TELEMETRY_DIR = APP_DIR.parent / "telemetry"
_SKIP_API_LOG_PREFIXES = ("/static/", "/telemetry/", "/events", "/api/time")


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


def create_app(
    store: BankStore | None = None,
    log_dir: Path | None = None,
    scorer_url: str | None = None,
    registry: AgentRegistry | None = None,
    authorities: frozenset[str] | None = None,
) -> FastAPI:
    """Build and configure the mock bank FastAPI app.

    registry defaults to data/state/agent_registry.json. authorities are the bank's own host
    names for checking signatures; by default they come from the socket each request arrived on.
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
    app.state.logger = SessionLogger(log_dir=log_dir)
    app.state.scorer_url = scorer_url
    app.state.registry = registry if registry is not None else load_agent_registry()
    app.state.nonces = NonceMemory()  # nonces of verified signatures, until they expire
    app.state.authorities = authorities
    app.state.templates = Jinja2Templates(directory=str(APP_DIR / "templates"))
    # Filters for how money, dates and ids look on screen (display only; see display.py).
    display.register(app.state.templates.env)
    app.mount("/static", StaticFiles(directory=str(APP_DIR / "static")), name="static")
    app.mount("/telemetry", StaticFiles(directory=str(TELEMETRY_DIR)), name="telemetry")

    async def log_agent_identity(request: Request, sid: str, customer_id: str | None) -> None:
        """PLAN 1.9: check an agent request's signature and log what the gateway found."""
        received = received_request(
            request.method,
            request.url.scheme,
            request.headers.raw,
            request.scope.get("raw_path") or request.scope["path"].encode("utf-8"),
            request.scope.get("query_string", b""),
        )
        if not is_agent_request(received):
            return  # a person's browser or a plain script: nothing to check, no event
        body = await request.body()  # Starlette keeps it, so the route can still read it
        own = app.state.authorities or bank_authorities(
            request.scope.get("server"), request.url.scheme
        )
        try:
            result = check_agent_request(
                received,
                body,
                registry=app.state.registry,
                nonces=app.state.nonces,
                now_ms=now_ms(),
                own_authorities=own,
            )
        except Exception:  # fail safe (AGENTS.md invariant 4): an error is never "verified"
            result = IdentityResult("failed", "malformed")
        path = request.url.path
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
        path = request.url.path
        existing_sid = request.cookies.get(LOG_COOKIE)
        logger_inst: SessionLogger = app.state.logger

        set_cookie = False
        if not existing_sid or logger_inst.is_expired(existing_sid):
            if existing_sid and existing_sid in logger_inst.active_sessions():
                finished = logger_inst.finalize(existing_sid)
                post_observe(finished, scorer_url=app.state.scorer_url)
            sid = new_session_id()
            set_cookie = True
        else:
            sid = existing_sid

        request.state.log_session_id = sid
        request.state.end_visit = False

        token = request.cookies.get(SESSION_COOKIE)
        if not path.startswith(_SKIP_API_LOG_PREFIXES):
            customer_id = app.state.store.sessions.get(token) if token else None
            await log_agent_identity(request, sid, customer_id)

        t0 = time.perf_counter()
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

        if getattr(request.state, "end_visit", False):
            finished = logger_inst.finalize(sid)
            post_observe(finished, scorer_url=app.state.scorer_url)
            response.delete_cookie(LOG_COOKIE)
        elif set_cookie and not path.startswith(_SKIP_API_LOG_PREFIXES):
            response.set_cookie(LOG_COOKIE, sid, httponly=False, samesite="lax")

        return response

    app.include_router(router)
    return app


app = create_app()
