"""The agents' models: local ones served by Ollama, and Claude Haiku through the Claude API.

The design's agents ran on local models at no cost (decisions/agents-bots-and-models.md). On
2026-12-11 the lead moved the page-code and accessibility-tree runs to Claude Haiku 5.5, paid
from the API credits that come with the lead's Claude plan, because the local models finished
almost no task (decisions/agents-on-claude-haiku.md). Screenshot runs stay on Qwen3-VL.
"""

from __future__ import annotations

import hashlib
import os

import httpx

OLLAMA_HOST = os.environ.get("OLLAMA_HOST_URL", "http://127.0.0.1:11434")
CONTEXT = int(os.environ.get("KYA_AGENT_CONTEXT", "16384"))  # PLAN 2.4: 16k-32k; 16k fits 8 GB

# Claude settings for every run. Thinking off and the lowest effort: the agent answers fast and
# deliberates little, like the cheap, quick agents operators actually deploy, and it weighs the
# text it reads less carefully, which is the agent the attack runs need (the lead, 2026-12-11).
# No temperature: the current API refuses sampling settings.
CLAUDE_THINKING = {"type": "disabled"}
CLAUDE_OUTPUT_CONFIG = {"effort": "low"}
CLAUDE_MAX_TOKENS = 4096


def is_claude(model: str) -> bool:
    return model.startswith("claude-")


def ollama_options(model: str) -> dict:
    """Same settings for every run: the context length, and a fixed temperature so a run's
    behaviour comes from its page and task, not from a dice roll we didn't record."""
    options: dict = {"num_ctx": CONTEXT, "temperature": 0.2}
    if model.startswith("qwen3"):  # Qwen3 thinks aloud first unless told not to (PLAN 2.4: off)
        options["think"] = False
    return options


def model_digest(model: str) -> str:
    """The exact model, for the label (PLAN 2.4): Ollama's digest of the weights, or for Claude,
    which publishes no weights, a hash of the model id (the id names one fixed snapshot)."""
    if is_claude(model):
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise SystemExit("ANTHROPIC_API_KEY is not set: put it in .env")
        return hashlib.sha256(f"anthropic:{model}".encode()).hexdigest()
    tags = httpx.get(f"{OLLAMA_HOST}/api/tags", trust_env=False, timeout=10).json()["models"]
    wanted = model if ":" in model else f"{model}:latest"
    found = next((m for m in tags if m["name"] == wanted or m["model"] == wanted), None)
    if found is None:
        raise SystemExit(f"model not found: run  ollama pull {model}")
    return found["digest"]
