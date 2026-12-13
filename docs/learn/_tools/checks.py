"""Checks for the KYA learning books: the leak scan, the PDF checks, and page images.

The leak scan reads the assembled book before it is printed. Its errors stop the build:
  - key material, an API key, a salt value, a user's home folder, an email address;
  - a volunteer's pseudonym or session id (P-…, HS-…);
  - a word that appears in actors/humans/CONSENT_FORM.md and nowhere in our shared reference
    texts, which is how a real first name would look. It names the place, never the word.
Its warnings are for a person to read: run and visit ids that aren't in the goldens or the
examples, and sentences that pair the test split with a number (nothing is computed on test).

The PDF checks: pages; every font embedded and IBM Plex; a bookmark for every chapter title.
Page images use PyMuPDF (AGPL), which is never a project dependency: it is imported only if
KYA_BOOKS_PYLIB points at a folder that holds it (the session's scratchpad).
"""

from __future__ import annotations

import os
import re
import sys
import tomllib
from collections.abc import Callable
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path


class _Text(HTMLParser):
    """The visible text of the assembled book, one string per block, without SVG internals."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("style", "script"):
            self.skip += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in ("style", "script"):
            self.skip -= 1
        if tag in (
            "p",
            "li",
            "pre",
            "td",
            "th",
            "dd",
            "dt",
            "h1",
            "h2",
            "h3",
            "h4",
            "figcaption",
            "tspan",
            "text",
        ):
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.skip:
            self.parts.append(data)


def visible_text(page_html: str) -> str:
    parser = _Text()
    parser.feed(page_html)
    return "".join(parser.parts)


ERRORS = [
    (re.compile(r"sk-ant-[A-Za-z0-9_-]{6,}"), "an Anthropic API key shape"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "a PEM private key"),
    (re.compile(r'"d"\s*:\s*"[A-Za-z0-9_-]{40,}"'), "the private part of a JWK"),
    (re.compile(r"KYA_HASH_SALT\s*=\s*[^\s<.,;)]+"), "a salt value"),
    (re.compile(r"ANTHROPIC_API_KEY\s*=\s*[^\s<.,;)]+"), "an API key value"),
    (re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+[^\\/\s]+", re.I), "a user's home folder"),
    (re.compile(r"[\w.+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}(?:\.[A-Za-z]{2,})*"), "an email address"),
    (re.compile(r"\bP-\d{3}\b"), "a volunteer pseudonym"),
    (re.compile(r"\bHS-[0-9A-Za-z][\w-]*"), "a volunteer session id"),
    (re.compile(r"(?<![\d-])(?:\+91[- ]?)?[6-9]\d{9}(?!\d)"), "a phone-number shape"),
]
WARNINGS = [
    (re.compile(r"\bR-\d{5}\b"), "a run id"),
    (re.compile(r"\bS-[0-9a-f]{12}\b"), "a recorded visit id"),
]
TEST_NUMBER = re.compile(
    r"[^.\n]*\btest(?:[- ]split| set|ing split)?\b[^.\n]*?\b\d+(?:\.\d+)?\s*%?[^.\n]*", re.I
)
REFERENCE_TEXTS = [
    "AGENTS.md",
    "docs/PLAN.md",
    "contracts/EVENTS.md",
    "contracts/LABELS.md",
    "contracts/MANDATE.md",
]


def _known_ids(
    git_show: Callable[[str], str], git_ls: Callable[[list[str]], list[str]]
) -> set[str]:
    """Run and visit ids we wrote ourselves: the goldens', the examples', and the visits of the
    private banks this book's own captures started (docs/learn/_captures/, never data/raw/)."""
    ids: set[str] = set()
    for path in git_ls(["contracts/golden", "contracts/examples"]):
        if path.endswith((".json", ".jsonl", ".md")):
            ids.update(re.findall(r"\b(?:R-\d{5}|S-[0-9a-f]{12})\b", git_show(path)))
    tools = Path(__file__).resolve().parent
    specs: dict[str, dict[str, object]] = {}
    for path in [tools / "captures.toml", *sorted((tools / "captures").glob("*.toml"))]:
        if path.exists():
            specs.update(tomllib.loads(path.read_text(encoding="utf-8")))
    for name, spec in specs.items():
        capture = tools.parent / "_captures" / f"{name}.txt"
        if spec.get("bank") and capture.exists():  # capture.py's own bank, logging to a temp folder
            ids.update(re.findall(r"\bS-[0-9a-f]{12}\b", capture.read_text(encoding="utf-8")))
    return ids


def _consent_words(git_show: Callable[[str], str]) -> set[str]:
    """Capitalised words in the consent form that no shared reference text uses (name-like)."""
    form = set(re.findall(r"\b[A-Z][a-z]{2,}\b", git_show("actors/humans/CONSENT_FORM.md")))
    common: set[str] = set()
    for path in REFERENCE_TEXTS:
        common.update(w.lower() for w in re.findall(r"[A-Za-z]+", git_show(path)))
    return {w for w in form if w.lower() not in common}


def leak_scan(
    page_html: str, git_show: Callable[[str], str], git_ls: Callable[[list[str]], list[str]]
) -> list[tuple[str, str]]:
    text = visible_text(page_html)
    lines = text.split("\n")
    findings: list[tuple[str, str]] = []
    known = _known_ids(git_show, git_ls)
    names = _consent_words(git_show)
    for number, line in enumerate(lines, 1):
        for pattern, what in ERRORS:
            if pattern.search(line):
                findings.append(("error", f"{what} in text line {number}: {line.strip()[:90]!r}"))
        for pattern, what in WARNINGS:
            for found in pattern.findall(line):
                if found not in known:
                    findings.append(("warning", f"{what} {found} in text line {number}"))
        words = set(re.findall(r"\b[A-Z][a-z]{2,}\b", line))
        if words & names:
            # never print the word: it may be a real person's name
            findings.append(
                ("error", f"a word from the consent form that may be a name, text line {number}")
            )
        for sentence in TEST_NUMBER.findall(line):
            findings.append(
                (
                    "review",
                    f"test and a number together, text line {number}: {sentence.strip()[:110]!r}",
                )
            )
    return findings


def chapter_titles(page_html: str) -> list[str]:
    titles = []
    for m in re.finditer(r"<h1[^>]*>(.*?)</h1>", page_html, flags=re.S):
        titles.append(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", m.group(1))).strip())
    return titles


@dataclass
class PdfReport:
    lines: list[str] = field(default_factory=list)
    failed: bool = False

    def fail(self, line: str) -> None:
        self.lines.append(f"FAIL {line}")
        self.failed = True


def _fonts(reader) -> dict[str, bool]:  # type: ignore[no-untyped-def]
    found: dict[str, bool] = {}

    def walk(resources, seen: set[int]) -> None:  # type: ignore[no-untyped-def]
        if resources is None:
            return
        resources = resources.get_object()
        for ref in (resources.get("/Font") or {}).values():
            font = ref.get_object()
            name = str(font.get("/BaseFont", "?"))
            descriptor = font.get("/FontDescriptor")
            if descriptor is None and font.get("/DescendantFonts"):
                descriptor = font["/DescendantFonts"][0].get_object().get("/FontDescriptor")
            descriptor = descriptor.get_object() if descriptor is not None else {}
            embedded = any(k in descriptor for k in ("/FontFile", "/FontFile2", "/FontFile3"))
            if font.get("/Subtype") == "/Type3":
                name, embedded = f"{name} (Type3)", True
            found[name] = found.get(name, True) and embedded
        for ref in (resources.get("/XObject") or {}).values():
            obj = ref.get_object()
            if id(obj) not in seen and obj.get("/Resources") is not None:
                seen.add(id(obj))
                walk(obj["/Resources"], seen)

    for page in reader.pages:
        walk(page.get("/Resources"), set())
    return found


def _outline_titles(outline) -> list[str]:  # type: ignore[no-untyped-def]
    titles: list[str] = []
    for item in outline:
        if isinstance(item, list):
            titles.extend(_outline_titles(item))
        else:
            titles.append(re.sub(r"\s+", " ", str(item.title)).strip())
    return titles


def check_pdf(pdf: Path, expect_bookmarks: list[str]) -> PdfReport:
    from pypdf import PdfReader

    report = PdfReport()
    reader = PdfReader(str(pdf))
    report.lines.append(f"pages: {len(reader.pages)}")
    for name, embedded in sorted(_fonts(reader).items()):
        plex = "IBMPlex" in name.replace(" ", "")
        if not embedded:
            report.fail(f"font not embedded: {name}")
        elif not plex:
            report.fail(f"font that isn't IBM Plex: {name}")
        else:
            report.lines.append(f"font embedded: {name}")
    titles = _outline_titles(reader.outline)
    report.lines.append(f"bookmarks: {len(titles)}")
    for title in expect_bookmarks:
        if title not in titles:
            report.fail(f"no bookmark for {title!r}")
    return report


def render_pngs(pdf: Path, folder: Path, spreads: bool = False, dpi: int = 110) -> list[Path]:
    pylib = os.environ.get("KYA_BOOKS_PYLIB")
    if pylib and pylib not in sys.path:
        sys.path.insert(0, pylib)
    try:
        import pymupdf
    except ImportError:
        print("  (page images skipped: set KYA_BOOKS_PYLIB to a folder holding PyMuPDF)")
        return []
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.png"):
        old.unlink()
    doc = pymupdf.open(str(pdf))
    written = []
    if not spreads:
        for i, page in enumerate(doc, 1):
            out = folder / f"page-{i:03d}.png"
            page.get_pixmap(dpi=dpi).save(str(out))
            written.append(out)
    else:
        # page 1 alone (a right-hand page), then 2-3, 4-5 ... as a reader sees them open
        width, height = doc[0].rect.width, doc[0].rect.height
        groups = [[0]] + [[i, i + 1] for i in range(1, len(doc), 2)]
        for group in groups:
            sheet = pymupdf.open()
            spread = sheet.new_page(width=width * 2 + 12, height=height)
            spread.draw_rect(spread.rect, color=None, fill=(0.85, 0.87, 0.86))
            for slot, index in enumerate(group):
                if index < len(doc):
                    x = width + 12 if (slot == 1 or len(group) == 1) else 0
                    spread.show_pdf_page(pymupdf.Rect(x, 0, x + width, height), doc, index)
            out = folder / f"spread-{group[0] + 1:03d}.png"
            spread.get_pixmap(dpi=dpi).save(str(out))
            written.append(out)
    print(f"  page images: {len(written)} in {folder}")
    return written
