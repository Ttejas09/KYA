"""FastAPI application factory for the KYA mock bank."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from bank.app.routes import router
from bank.app.store import BankStore, seed_store

APP_DIR = Path(__file__).resolve().parent


def create_app(store: BankStore | None = None) -> FastAPI:
    """Build and configure the mock bank FastAPI app."""
    app = FastAPI(title="KYA Synthetic Bank", version="0.1.0")
    app.state.store = store if store is not None else seed_store()
    app.state.templates = Jinja2Templates(directory=str(APP_DIR / "templates"))
    app.mount("/static", StaticFiles(directory=str(APP_DIR / "static")), name="static")
    app.include_router(router)
    return app


app = create_app()
