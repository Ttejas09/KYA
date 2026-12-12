"""Enforces the "who may import whom" table in AGENTS.md §5, plus invariant 1 for the engine.

Why: areas talk only through contracts/ and common/, so several people can work at once
without breaking each other. And the engine (the scoring path) must never call a network
or an LLM, so the defender itself can't be prompt-injected.

Keep ALLOWED in sync with the table in AGENTS.md §5.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

# Area -> other areas it may import. Every area may always import itself.
ALLOWED: dict[str, set[str]] = {
    "common": set(),
    "engine": {"common"},
    "jobs": {"common"},
    "bank": {"common", "jobs"},  # the write-time jobs run when the bank writes an event (3.6)
    "attacker_site": {"common"},
    "actors": {"common"},
    "simulation": {"common"},
    # Replays rebuild the state store with the same after-session updaters as the live service.
    "training": {"common", "engine", "jobs"},
    "evaluation": {"common", "engine", "jobs", "training"},  # the same replay and data (4.5)
    "console": {"common"},
    # The one process that owns the state store: wires the engine (reads) and jobs (writes).
    "service": {"common", "engine", "jobs"},
}
AREAS = set(ALLOWED)

# Modules that make network calls or run an LLM. Banned anywhere under engine/ (invariant 1).
# Serving POST /score (fastapi, uvicorn) is allowed: that's receiving a request, not calling out.
BANNED_IN_ENGINE = (
    "requests",
    "httpx",
    "aiohttp",
    "urllib3",
    "urllib.request",
    "http.client",
    "socket",
    "ollama",
    "openai",
    "anthropic",
    "transformers",
    "torch",
    "browser_use",
    "playwright",
    "selenium",
)


def imports_in(path: Path) -> Iterator[tuple[str, int]]:
    """Yield (full module name, line number) for every absolute import in a file."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name, node.lineno
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            yield node.module, node.lineno


def python_files(area: str) -> list[Path]:
    return sorted((ROOT / area).rglob("*.py"))


@pytest.mark.parametrize("area", sorted(AREAS))
def test_area_imports_only_allowed_areas(area: str) -> None:
    allowed = ALLOWED[area] | {area}
    problems = []
    for path in python_files(area):
        for module, line in imports_in(path):
            top = module.split(".")[0]
            if top in AREAS and top not in allowed:
                problems.append(f"{path.relative_to(ROOT)}:{line} imports '{top}'")
    assert not problems, "Forbidden imports (see AGENTS.md §5):\n" + "\n".join(problems)


def test_engine_never_imports_network_or_llm_code() -> None:
    problems = []
    for path in python_files("engine"):
        for module, line in imports_in(path):
            for banned in BANNED_IN_ENGINE:
                if module == banned or module.startswith(banned + "."):
                    problems.append(f"{path.relative_to(ROOT)}:{line} imports '{module}'")
    assert not problems, "engine/ must not call a network or an LLM:\n" + "\n".join(problems)


def test_every_area_folder_is_in_the_table() -> None:
    # A new top-level area has to be added to the table (and AGENTS.md) on purpose.
    for area in AREAS:
        assert (ROOT / area).is_dir(), f"'{area}' is in the table but has no folder"
