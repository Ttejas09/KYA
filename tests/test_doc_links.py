"""Every relative link in the repo's Markdown files points to a file that exists.

The docs are evidence: assumptions.md, for example, points judges to the exact file or test that
enforces each assumption. If a file is renamed or moved, this test fails, so the docs can't
quietly go stale.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".venv", ".git", "node_modules", ".pytest_cache", ".ruff_cache"}
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
EXTERNAL = ("http://", "https://", "mailto:", "#")


def markdown_files() -> list[Path]:
    return sorted(
        path
        for path in ROOT.rglob("*.md")
        if not SKIP_DIRS.intersection(part for part in path.relative_to(ROOT).parts)
    )


def relative_links(path: Path) -> list[str]:
    """Link targets outside fenced code blocks that point inside the repository."""
    links, in_code = [], False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.lstrip().startswith("```"):
            in_code = not in_code
            continue
        if not in_code:
            links += [target for target in LINK.findall(line) if not target.startswith(EXTERNAL)]
    return links


def test_the_checker_really_finds_links():
    """Guards against a pattern that matches nothing, which would make every page 'pass'."""
    assert len(relative_links(ROOT / "docs" / "decisions" / "assumptions.md")) >= 20


def test_a_broken_link_is_caught(tmp_path):
    page = tmp_path / "page.md"
    page.write_text(
        "[a](missing.md) [b](https://example.com) [c](#top)\n```\n[d](in-code.md)\n```\n"
    )
    assert relative_links(page) == ["missing.md"]


@pytest.mark.parametrize("path", markdown_files(), ids=lambda p: str(p.relative_to(ROOT)))
def test_relative_links_point_to_existing_files(path):
    broken = [
        target
        for target in relative_links(path)
        if not (path.parent / target.split("#")[0]).exists()
    ]
    assert not broken, f"broken links in {path.relative_to(ROOT)}: {broken}"
