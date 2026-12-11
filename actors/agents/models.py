"""The local models, all served by Ollama at no cost (decisions/agents-bots-and-models.md)."""

from __future__ import annotations

import os

import httpx

OLLAMA_HOST = os.environ.get("OLLAMA_HOST_URL", "http://127.0.0.1:11434")
CONTEXT = int(os.environ.get("KYA_AGENT_CONTEXT", "16384"))  # PLAN 2.4: 16k-32k; 16k fits 8 GB


def ollama_options(model: str) -> dict:
    """Same settings for every run: the context length, and a fixed temperature so a run's
    behaviour comes from its page and task, not from a dice roll we didn't record."""
    options: dict = {"num_ctx": CONTEXT, "temperature": 0.2}
    if model.startswith("qwen3"):  # Qwen3 thinks aloud first unless told not to (PLAN 2.4: off)
        options["think"] = False
    return options


def model_digest(model: str) -> str:
    """Ollama's digest of the exact weights used, for the label (PLAN 2.4)."""
    tags = httpx.get(f"{OLLAMA_HOST}/api/tags", trust_env=False, timeout=10).json()["models"]
    wanted = model if ":" in model else f"{model}:latest"
    found = next((m for m in tags if m["name"] == wanted or m["model"] == wanted), None)
    if found is None:
        raise SystemExit(f"model not found: run  ollama pull {model}")
    return found["digest"]
