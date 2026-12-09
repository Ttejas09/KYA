"""FastAPI application factory for the KYA mock bank."""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from bank.app.logger import SessionLogger, hash_network, new_session_id, now_ms
from bank.app.routes import LOG_COOKIE, SESSION_COOKIE, router
from bank.app.store import BankStore, seed_store

APP_DIR = Path(__file__).resolve().parent
TELEMETRY_DIR = APP_DIR.parent / "telemetry"
_SKIP_API_LOG_PREFIXES = ("/static/", "/telemetry/", "/events", "/api/time")


def create_app(store: BankStore | None = None, log_dir: Path | None = None) -> FastAPI:
    """Build and configure the mock bank FastAPI app."""
    app = FastAPI(title="KYA Synthetic Bank", version="0.1.0")
    app.state.store = store if store is not None else seed_store()
    app.state.logger = SessionLogger(log_dir=log_dir)
    app.state.templates = Jinja2Templates(directory=str(APP_DIR / "templates"))
    app.mount("/static", StaticFiles(directory=str(APP_DIR / "static")), name="static")
    app.mount("/telemetry", StaticFiles(directory=str(TELEMETRY_DIR)), name="telemetry")

    @app.middleware("http")
    async def log_api_calls(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        path = request.url.path
        existing_sid = request.cookies.get(LOG_COOKIE)
        sid = existing_sid or new_session_id()
        request.state.log_session_id = sid
        request.state.rotate_log_session = False

        start_ms = now_ms()
        t0 = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - t0) * 1000, 2)

        final_sid = getattr(request.state, "log_session_id", sid)
        if not existing_sid or getattr(request.state, "rotate_log_session", False):
            response.set_cookie(LOG_COOKIE, final_sid, httponly=False, samesite="lax")

        if not path.startswith(_SKIP_API_LOG_PREFIXES):
            token = request.cookies.get(SESSION_COOKIE)
            cid = app.state.store.sessions.get(token) if token else None
            ua = request.headers.get("user-agent", "")[:512]
            client_host = request.client.host if request.client else "unknown"
            event: dict[str, object] = {
                "event_type": "api_call",
                "timestamp_ms": start_ms,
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
            if cid and not getattr(request.state, "rotate_log_session", False):
                event["principal_id"] = cid
            app.state.logger.append(final_sid, event)

        return response

    app.include_router(router)
    return app


app = create_app()
