"""FastAPI application factory for the KYA mock bank (B1, B5, B11)."""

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
from bank.stepup import post_observe

APP_DIR = Path(__file__).resolve().parent
TELEMETRY_DIR = APP_DIR.parent / "telemetry"
_SKIP_API_LOG_PREFIXES = ("/static/", "/telemetry/", "/events", "/api/time")


def create_app(
    store: BankStore | None = None,
    log_dir: Path | None = None,
    scorer_url: str | None = None,
) -> FastAPI:
    """Build and configure the mock bank FastAPI app."""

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
    app.state.templates = Jinja2Templates(directory=str(APP_DIR / "templates"))
    # Filters for how money, dates and ids look on screen (display only; see display.py).
    display.register(app.state.templates.env)
    app.mount("/static", StaticFiles(directory=str(APP_DIR / "static")), name="static")
    app.mount("/telemetry", StaticFiles(directory=str(TELEMETRY_DIR)), name="telemetry")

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

        t0 = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - t0) * 1000, 2)

        if not path.startswith(_SKIP_API_LOG_PREFIXES):
            token = request.cookies.get(SESSION_COOKIE)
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
