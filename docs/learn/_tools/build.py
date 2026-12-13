"""Build the KYA learning books: one offline command, from the chapters to the PDFs.

    .venv\\Scripts\\python.exe docs\\learn\\_tools\\build.py --book 1             (a whole book)
    .venv\\Scripts\\python.exe docs\\learn\\_tools\\build.py --book 1 --only 1.9  (one chapter)
    .venv\\Scripts\\python.exe docs\\learn\\_tools\\build.py --book sheet   (the component sheet)

In order:
 1. diagrams: each book-N/diagrams/*.mmd becomes the .svg beside it (Mermaid in Chromium);
    skipped when the .svg already records the same source hash;
 2. charts: each book-N/charts/*.py writes the .svg beside it (matplotlib; data read at the pin);
 3. assembly: the chapters in book.toml's order, every marker filled from the pinned commit
    (code), the recorded captures (terminal output) and the figures. A marker that can't be
    filled exactly stops the build and names itself;
 4. the leak scan (checks.py) on the assembled text, before anything is printed;
 5. Paged.js lays the pages out in Playwright's Chromium, which prints the PDF, with bookmarks
    from the headings;
 6. checks on the PDF: pages, fonts (IBM Plex only, all embedded), a bookmark per chapter.

Nothing here touches the network or any file outside docs/learn/ except by reading the repo
at the pinned commit (git show) and the bank's guilloche drawing.
"""

from __future__ import annotations

import argparse
import contextlib
import functools
import hashlib
import html
import http.server
import json
import os
import re
import subprocess
import sys
import threading
import tomllib
from dataclasses import dataclass
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
LEARN = TOOLS.parent
REPO = LEARN.parent.parent
BUILD = TOOLS / "build"
CAPTURES = LEARN / "_captures"
SHARED = TOOLS / "shared"
DIAGRAM_RENDERER = "2"  # bump when render_diagrams changes what it writes, to redraw every diagram
COLUMN_PX = 620  # the text column inside a box: 164 mm at 96 px per inch
MIN_DIAGRAM_PT = 7.0
MAX_EXCERPT_LINES = 26  # the spec says "at most about 25"; one line of slack for a closing bracket
LONG_EXCERPT_LINES = 14  # longer excerpts may break across pages, between lines

sys.path.insert(0, str(TOOLS))
import backmatter  # noqa: E402  (the same folder, no side effects)
import capture  # noqa: E402
import checks  # noqa: E402


@contextlib.contextmanager
def serve_learn():  # type: ignore[no-untyped-def]
    """Serve docs/learn/ on 127.0.0.1 for the build's own browser, then stop.

    Paged.js re-reads stylesheets with requests that Chromium blocks on file:// pages, so the
    books are laid out over HTTP. Only docs/learn/ is served, on a port the system picks."""

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args: object) -> None:
            pass

    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Quiet, directory=str(LEARN))
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


def url_of(path: Path, base: str) -> str:
    return f"{base}/{path.resolve().relative_to(LEARN).as_posix()}"


class BuildError(Exception):
    """A marker or a figure that can't be filled exactly. The build stops."""


def pin() -> str:
    return (TOOLS / "pin.txt").read_text(encoding="utf-8").strip()


@functools.cache
def git_show(path: str) -> str:
    """A file's text at the pinned commit, never the working tree (later edits can't leak in).

    The books' own files (docs/learn/..., such as the toy examples) aren't part of the repo's
    history yet, so they are read from disk and their captions say so.
    """
    if path.startswith("docs/learn/"):
        return (REPO / path).read_text(encoding="utf-8")
    done = subprocess.run(
        ["git", "-C", str(REPO), "show", f"{pin()}:{path}"],
        capture_output=True,
    )
    if done.returncode != 0:
        raise BuildError(f"{path} doesn't exist at {pin()[:7]}")
    return done.stdout.decode("utf-8")


def git_ls(folders: list[str]) -> list[str]:
    """Every file under these folders at the pinned commit."""
    done = subprocess.run(
        ["git", "-C", str(REPO), "ls-tree", "-r", "--name-only", pin(), *folders],
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.split()


def sha256(*parts: str | bytes) -> str:
    h = hashlib.sha256()
    for part in parts:
        h.update(part.encode("utf-8") if isinstance(part, str) else part)
    return h.hexdigest()


def attrs_of(tag: str) -> dict[str, str]:
    return {k: html.unescape(v) for k, v in re.findall(r'([\w-]+)="([^"]*)"', tag)}


def parse_ranges(text: str) -> list[tuple[int, int]]:
    ranges = []
    for part in text.split(","):
        a, _, b = part.strip().partition("-")
        start, end = int(a), int(b or a)
        if end < start:
            raise BuildError(f"range {part} runs backwards")
        ranges.append((start, end))
    return ranges


# ---------- step statuses, read from PLAN.md at the pin ----------

STATUS_WORDS = {
    "x": ("done", "Done"),
    "~": ("in-progress", "In progress"),
    " ": ("not-started", "Not started"),
}


@functools.cache
def plan_statuses() -> dict[str, str]:
    found = {}
    for line in git_show("docs/PLAN.md").splitlines():
        m = re.match(r"^###\s+\[(x| |~)\]\s+(\d+\.\d+)\s", line)
        if m:
            found[m.group(2)] = m.group(1)
    return found


def status_of(step: str) -> str:
    """'x', '~' or ' ' for a step id; a range such as 1.2-1.6 is done only if every step is."""
    statuses = plan_statuses()
    if "-" in step:
        a, b = step.split("-")
        stage, first = a.split(".")
        last = int(b.split(".")[1])
        marks = [statuses.get(f"{stage}.{n}") for n in range(int(first), last + 1)]
    else:
        marks = [statuses.get(step)]
    if any(m is None for m in marks):
        raise BuildError(f"step {step} isn't a heading in docs/PLAN.md at {pin()[:7]}")
    if all(m == "x" for m in marks):
        return "x"
    return "~" if any(m in "x~" for m in marks) else " "


# ---------- diagrams ----------


def render_diagrams(folders: list[Path], only: set[str] | None = None) -> None:
    sources = [p for folder in folders if folder.is_dir() for p in sorted(folder.glob("*.mmd"))]
    if only is not None:  # a one-chapter build draws only its own diagrams
        sources = [p for p in sources if p.stem in only]
    theme = (SHARED / "mermaid-theme.json").read_text(encoding="utf-8")
    mermaid_js = (TOOLS / "vendor" / "mermaid.min.js").read_bytes()
    stale = []
    for src in sources:
        digest = sha256(src.read_text(encoding="utf-8"), theme, mermaid_js, DIAGRAM_RENDERER)
        out = src.with_suffix(".svg")
        if out.exists() and f"source-sha256: {digest}" in out.read_text(encoding="utf-8")[:200]:
            continue
        stale.append((src, out, digest))
    if not stale:
        return
    from playwright.sync_api import sync_playwright

    BUILD.mkdir(exist_ok=True)
    page_file = BUILD / f"mermaid-render-{os.getpid()}.html"
    page_file.write_text(
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<link rel='stylesheet' href='../shared/book.css'>"
        "<script src='../vendor/mermaid.min.js'></script></head><body></body></html>",
        encoding="utf-8",
    )
    config = json.loads(theme)
    with serve_learn() as base, sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(url_of(page_file, base))
        page.evaluate(
            """async () => { await Promise.all(['400','500','600'].map(w =>
                 document.fonts.load(w + ' 13px "IBM Plex Sans"')).concat(
                 [document.fonts.load('400 13px "IBM Plex Mono"')])); }"""
        )
        for src, out, digest in stale:
            name = "d-" + re.sub(r"[^a-z0-9]+", "-", src.stem.lower())
            try:
                svg = page.evaluate(
                    """async ([id, code, cfg]) => {
                         mermaid.initialize(cfg);
                         const { svg } = await mermaid.render(id, code);
                         return svg; }""",
                    [name, src.read_text(encoding="utf-8"), config],
                )
            except Exception as error:  # Mermaid's own parse message names the line
                raise BuildError(f"diagram {src.name}: {error}") from None
            # Some marks (a sequence diagram's numbers) carry font-family="sans-serif", which
            # Chromium prints in Arial; the books embed only IBM Plex.
            svg = re.sub(r'font-family="[^"]*"', 'font-family="IBM Plex Sans"', svg)
            out.write_text(
                f"<!-- source-sha256: {digest} -->\n{svg}\n", encoding="utf-8", newline="\n"
            )
            print(f"  drew {src.relative_to(LEARN)}")
        browser.close()
        page_file.unlink(missing_ok=True)


# ---------- charts ----------


def render_charts(folders: list[Path], only: set[str] | None = None) -> None:
    style = (
        (SHARED / "chart_style.py").read_text(encoding="utf-8")
        if (SHARED / "chart_style.py").exists()
        else ""
    )
    for folder in folders:
        for script in sorted(folder.glob("*.py")) if folder.is_dir() else []:
            if only is not None and script.stem not in only:
                continue
            out = script.with_suffix(".svg")
            digest = sha256(script.read_text(encoding="utf-8"), style, pin())
            if out.exists() and f"source-sha256: {digest}" in out.read_text(encoding="utf-8")[:200]:
                continue
            tree = capture.pin_tree()  # our code, as it was at the pin
            env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(SHARED), str(tree)])}
            done = subprocess.run(
                [sys.executable, str(script), "--pin", pin(), "--out", str(out)],
                cwd=tree,
                env=env,
                capture_output=True,
                text=True,
            )
            if done.returncode != 0:
                raise BuildError(f"chart {script.name} failed:\n{done.stderr[-2000:]}")
            body = out.read_text(encoding="utf-8")
            body = re.sub(r"^<\?xml[^>]*>\s*", "", body)
            out.write_text(
                f"<!-- source-sha256: {digest} -->\n{body}", encoding="utf-8", newline="\n"
            )
            print(f"  drew {script.relative_to(LEARN)}")


# ---------- markers ----------


@functools.cache
def highlighted_lines(path: str) -> list[str]:
    """The file at the pin, highlighted, one self-contained HTML string per source line."""
    from pygments import highlight
    from pygments.formatters import HtmlFormatter
    from pygments.lexers import TextLexer, get_lexer_for_filename
    from pygments.util import ClassNotFound

    source = git_show(path)
    try:
        lexer = get_lexer_for_filename(path, stripnl=False, ensurenl=True)
    except ClassNotFound:
        lexer = TextLexer(stripnl=False, ensurenl=True)
    # HtmlFormatter closes and reopens a token's span at each newline, so lines stand alone.
    out = highlight(source, lexer, HtmlFormatter(nowrap=True)).split("\n")
    lines = source.split("\n")
    if source.endswith("\n"):
        lines = lines[:-1]
    return out[: len(lines)]


def render_excerpt(tag: str) -> str:
    a = attrs_of(tag)
    path, _, spans = a["data-excerpt"].rpartition(":")
    ranges = parse_ranges(spans)
    anchors = [x for x in a.get("data-anchor", "").split("|")] if a.get("data-anchor") else []
    if not anchors:
        raise BuildError(f"excerpt {a['data-excerpt']} has no data-anchor")
    source = git_show(path).split("\n")
    lines = highlighted_lines(path)
    total = sum(end - start + 1 for start, end in ranges)
    if total > MAX_EXCERPT_LINES:
        raise BuildError(
            f"excerpt {a['data-excerpt']} is {total} lines (at most {MAX_EXCERPT_LINES})"
        )
    rows = []
    for index, (start, end) in enumerate(ranges):
        if end > len(lines):
            raise BuildError(f"excerpt {a['data-excerpt']}: the file has {len(lines)} lines")
        if index < len(anchors) and anchors[index]:
            first = source[start - 1].strip()
            if not first.startswith(anchors[index].strip()):
                raise BuildError(
                    f"excerpt {a['data-excerpt']}: line {start} at {pin()[:7]} is\n    {first!r}\n"
                    f"  but the anchor says\n    {anchors[index]!r}"
                )
        if index:
            rows.append('<span class="code-gap">…</span>')
        for n in range(start, end + 1):
            rows.append(
                f'<span class="code-line"><span class="lnum">{n}</span>{lines[n - 1]}</span>'
            )
    spans = [f"{s}–{e}" if s != e else f"{s}" for s, e in ranges]
    where = spans[0] if len(spans) == 1 else ", ".join(spans[:-1]) + " and " + spans[-1]
    word = "lines" if total > 1 else "line"
    caption = a.get("data-caption", "")
    trimmed = ", with a … where lines are left out" if len(ranges) > 1 else ""
    at = (
        ", one of this book's own files"
        if path.startswith("docs/learn/")
        else f" at commit {pin()[:7]}"
    )
    return (
        f'<figure class="excerpt{" long" if total > LONG_EXCERPT_LINES else ""}">'
        f'<pre class="hl">{"".join(rows)}</pre>'
        f'<figcaption><span class="src"><code>{html.escape(path)}</code>, {word} {where}'
        f"{at}{trimmed}.</span> {caption}</figcaption></figure>"
    )


def read_capture(name: str) -> tuple[dict[str, str], list[str]]:
    path = CAPTURES / f"{name}.txt"
    if not path.exists():
        raise BuildError(f"capture {name} not recorded yet (run capture.py {name})")
    head, lines = {}, path.read_text(encoding="utf-8").split("\n")
    for i, line in enumerate(lines):
        if line == "# ---":
            body = lines[i + 1 :]
            break
        key, _, value = line[2:].partition(": ")
        head[key] = value
    else:
        raise BuildError(f"capture {name} has no '# ---' line")
    while body and body[-1] == "":
        body.pop()
    return head, body


def command_tokens(command: str) -> str:
    """Each word of a command stays whole when it wraps, so "--log-dir" never splits at a dash."""
    return " ".join(f'<span class="tok">{html.escape(word)}</span>' for word in command.split(" "))


def render_capture(tag: str, allow_unpinned: bool) -> str:
    a = attrs_of(tag)
    head, body = read_capture(a["data-capture"])
    if head.get("commit") != pin() and not allow_unpinned:
        raise BuildError(
            f"capture {a['data-capture']} was recorded at "
            f"{head.get('commit', '?')[:7]}, not the pin"
        )
    if not head.get("clean", "").startswith("yes") and not allow_unpinned:
        raise BuildError(f"capture {a['data-capture']} was recorded with uncommitted changes")
    if a.get("data-lines"):
        shown = []
        for index, (start, end) in enumerate(parse_ranges(a["data-lines"])):
            if end > len(body):
                raise BuildError(f"capture {a['data-capture']} has {len(body)} lines")
            if index or start > 1:
                shown.append('<span class="gap">…</span>')
            shown.extend(html.escape(x) for x in body[start - 1 : end])
        if end < len(body):
            shown.append('<span class="gap">…</span>')
    else:
        shown = [html.escape(x) for x in body]
    return (
        f'<figure class="capture"><p class="cmd">{command_tokens(head["shown"])}</p>'
        f"<pre>{chr(10).join(shown)}</pre>"
        f"<figcaption><span>Real output, recorded at commit {head['commit'][:7]} "
        f"on {head['date'][:10]}"
        f"{', with a … where lines are left out' if a.get('data-lines') else ''}.</span>"
        f"<span>exit code {head['exit']}</span></figcaption></figure>"
    )


def render_figure(tag: str, kind: str, figures: Path) -> str:
    a = attrs_of(tag)
    name = a[f"data-{kind}"]
    svg_path = figures / f"{name}.svg"
    if not svg_path.exists():
        raise BuildError(f"{kind} {name}: {svg_path.relative_to(LEARN)} is missing")
    svg = svg_path.read_text(encoding="utf-8")
    svg = re.sub(r"^<!-- source-sha256: [0-9a-f]+ -->\s*", "", svg)
    width = a.get("data-width")
    style = f' style="width:{width};margin:0 auto"' if width else ""
    if kind == "diagram":
        natural = re.search(r"max-width:\s*([0-9.]+)px", svg)
        # Text sizes in the drawing's own rules; Mermaid's hover tooltip never prints.
        rules = [r for r in re.findall(r"[^{}]*\{[^{}]*\}", svg) if "Tooltip" not in r]
        sizes = [float(x) for r in rules for x in re.findall(r"font-size:\s*([0-9.]+)px", r)] or [
            13.0
        ]
        share = float(width.rstrip("%")) / 100 if width and width.endswith("%") else 1.0
        if natural:
            scale = min(1.0, COLUMN_PX * share / float(natural.group(1)))
            smallest_pt = min(sizes) * scale * 0.75
            if smallest_pt < MIN_DIAGRAM_PT:
                raise BuildError(
                    f"diagram {name}: {float(natural.group(1)):.0f} px wide, so its text prints at "
                    f"{smallest_pt:.1f} pt (at least {MIN_DIAGRAM_PT} pt): "
                    "make it narrower or taller"
                )
    return f'{tag}<div class="fig-body"{style}>{svg}</div>'


def check_source(match: re.Match[str]) -> str:
    """<span data-source="path:line">text</span> or "path#key.key" with data-round=N."""
    a = attrs_of(match.group(1))
    text = re.sub(r"<[^>]+>", "", match.group(2)).strip()
    where = a["data-source"]
    if "#" in where:
        path, _, keys = where.partition("#")
        value = json.loads(git_show(path))
        for key in keys.split("."):
            value = value[int(key)] if isinstance(value, list) else value[key]
        if "data-round" in a:
            value = f"{float(value):.{int(a['data-round'])}f}"
        if str(value) != text.replace(",", ""):
            raise BuildError(f"number {text!r} doesn't match {where} = {value!r} at {pin()[:7]}")
    else:
        path, _, line = where.rpartition(":")
        source = git_show(path).split("\n")
        if text not in source[int(line) - 1]:
            raise BuildError(f"{text!r} isn't on line {line} of {path} at {pin()[:7]}")
    return match.group(0)


BOX_LABELS = {
    "plain": "In plain words",
    "picture": "Picture it",
    "toy": "Toy example (not our code)",
    "real": "Real example from our repo",
    "why": "Why this and not that?",
    "decision": "Decision record",
    "try": "Try it",
    "wrong": "What went wrong",
    "judge": "Judge asks",
    "check": "Check yourself",
}


def label_box(match: re.Match[str]) -> str:
    tag = match.group(0)
    kind = match.group(1)
    if kind not in BOX_LABELS:
        raise BuildError(f"unknown box kind {kind!r}")
    title = attrs_of(tag).get("data-title")
    extra = f'<p class="box-title">{html.escape(title)}</p>' if title else ""
    return f'{tag}<p class="box-label">{BOX_LABELS[kind]}</p>{extra}'


def opener(tag: str) -> str:
    """The chapter's title band. A PLAN step takes its status from PLAN.md at the pin; a chapter
    that isn't a step (data-id="invariants", data-kicker="Stage 0") gives data-status itself."""
    a = attrs_of(tag)
    step = a.get("data-step", "")
    anchor = a.get("data-id") or f"ch-{step}"
    kicker = a.get("data-kicker", step)
    if a.get("data-status"):
        mark = {"done": "x", "in-progress": "~", "not-started": " "}.get(a["data-status"], "")
        if not mark:
            raise BuildError(f"data-status must be done, in-progress or not-started: {tag}")
    elif step:
        mark = status_of(step)
    else:
        raise BuildError(f"a chapter needs data-step or data-status: {tag}")
    css, words = STATUS_WORDS[mark]
    facts = [f'<dt>Status</dt><dd><span class="status {css}">{words}</span>']
    if a.get("data-pulled-forward"):
        facts[0] += ' <span class="status pulled-forward">Pulled forward from Stage 3</span>'
    facts[0] += "</dd>"
    if a.get("data-built-by"):
        facts.append(f"<dt>Built by</dt><dd>{html.escape(a['data-built-by'])}</dd>")
    if a.get("data-design"):
        facts.append(f"<dt>Design</dt><dd>{html.escape(a['data-design'])}</dd>")
    return (
        f'{tag}<header class="opener"><p class="step-id">{html.escape(kicker)}</p>'
        f'<h1 id="{html.escape(anchor)}">{html.escape(a["data-title"])}</h1>'
        f'<dl class="facts">{"".join(facts)}</dl></header>'
    )


def stage_map(steps: list[str], here: str) -> str:
    cells = ['<span class="label">Stage map</span>']
    for step in steps:
        css = "here" if step == here else ("done" if status_of(step) == "x" else "")
        cells.append(f'<span class="{css}">{html.escape(step)}</span>')
    return f'<nav class="stage-map" aria-label="Where this step sits">{"".join(cells)}</nav>'


def break_points_in_cells(cell: re.Match[str]) -> str:
    """Code in a table cell may wrap after "_" or "/", never in the middle of a word."""

    def soften(code: re.Match[str]) -> str:
        inner = re.sub(r"(?<=[_/])(?=\S)", "<wbr>", code.group(1))
        return f"<code>{inner}</code>"

    return re.sub(r"<code>([^<]*)</code>", soften, cell.group(0))


def assemble_chapter(text: str, book_dir: Path, steps: list[str], allow_unpinned: bool) -> str:
    first = re.search(r'<section class="chapter"[^>]*>', text)
    if first:
        tag = first.group(0)
        step = attrs_of(tag).get("data-step", "")
        text = text.replace(tag, opener(tag) + stage_map(steps, step), 1)
        text = text.replace("<h2>", '<h2 class="first">', 1)
    text = re.sub(
        r"<pre\s+data-excerpt=[^>]*>\s*</pre>", lambda m: render_excerpt(m.group(0)), text
    )
    text = re.sub(
        r"<pre\s+data-capture=[^>]*>\s*</pre>",
        lambda m: render_capture(m.group(0), allow_unpinned),
        text,
    )
    text = re.sub(
        r'<figure class="diagram"[^>]*data-diagram=[^>]*>',
        lambda m: render_figure(m.group(0), "diagram", book_dir / "diagrams"),
        text,
    )
    text = re.sub(
        r'<figure class="chart"[^>]*data-chart=[^>]*>',
        lambda m: render_figure(m.group(0), "chart", book_dir / "charts"),
        text,
    )
    text = re.sub(r'<aside class="box (\w+)[^"]*"[^>]*>', label_box, text)
    re.sub(r"<span ([^>]*data-source=[^>]*)>(.*?)</span>", check_source, text, flags=re.S)
    text = re.sub(r"<td\b[^>]*>.*?</td>", break_points_in_cells, text, flags=re.S)
    # relative images and links inside a chapter point into its own book folder
    text = re.sub(
        r'src="(?!https?:|data:|file:|#)([^"]+)"',
        lambda m: f'src="/{(book_dir / m.group(1)).resolve().relative_to(LEARN).as_posix()}"',
        text,
    )
    left = re.search(r"data-(?:excerpt|capture)=\"[^\"]*\"", text)
    if left:
        raise BuildError(f"a marker was left unfilled (is its <pre> empty?): {left.group(0)}")
    return text


@dataclass
class Book:
    key: str
    folder: Path
    title: str
    running: str
    pdf: Path
    steps: list[str]
    chapters: list[str]


def load_book(key: str, only: list[str]) -> Book:
    folder = TOOLS / "test" if key == "sheet" else LEARN / f"book-{key}"
    config = tomllib.loads((folder / "book.toml").read_text(encoding="utf-8"))
    chapters = config["chapters"]
    if only:
        missing = [c for c in only if c not in chapters]
        if missing:
            raise BuildError(f"not in book.toml: {missing}")
        chapters = only
    if only or key == "sheet":
        name = (
            f"{config['pdf'].removesuffix('.pdf')}{'-only-' + '-'.join(only) if only else ''}.pdf"
        )
        pdf = BUILD / name
    else:
        pdf = LEARN / config["pdf"]
    return Book(
        key, folder, config["title"], config["running"], pdf, config.get("steps", []), chapters
    )


def figures_named(book: Book) -> set[str]:
    """The diagrams and charts the chosen chapters ask for."""
    names: set[str] = set()
    for name in book.chapters:
        path = book.folder / "chapters" / f"{name}.html"
        if path.exists():
            text = path.read_text(encoding="utf-8")
            names.update(re.findall(r'data-(?:diagram|chart)="([^"]+)"', text))
    return names


@functools.cache
def known_files() -> set[str]:
    """Files at the pin, in the folders a book may name (never the blind ones)."""
    return set(git_ls(capture.PINNED_PATHS))


def contents(book: Book, texts: dict[str, str]) -> str:
    rows = []
    for name in book.chapters:
        text = texts.get(name, "")
        for m in re.finditer(r'<h1 id="([^"]+)"[^>]*>(.*?)</h1>', text, flags=re.S):
            label = re.sub(r"<[^>]+>", "", m.group(2))
            step = m.group(1).removeprefix("ch-") if m.group(1).startswith("ch-") else ""
            rows.append(
                f'<li><span class="s">{step}</span>'
                f'<span class="t"><a href="#{m.group(1)}">{label}</a></span></li>'
            )
    return (
        '<section class="front"><h1 id="contents">Contents</h1>'
        f'<nav class="toc"><ol>{"".join(rows)}</ol></nav></section>'
    )


def assemble(book: Book, allow_unpinned: bool) -> Path:
    texts = {}
    for name in book.chapters:
        if name == "contents" or name in backmatter.GENERATED:
            continue
        path = book.folder / "chapters" / f"{name}.html"
        if not path.exists():
            raise BuildError(f"chapter file missing: {path.relative_to(LEARN)}")
        try:
            texts[name] = assemble_chapter(
                path.read_text(encoding="utf-8"), book.folder, book.steps, allow_unpinned
            )
        except BuildError as error:
            raise BuildError(f"{path.relative_to(LEARN)}: {error}") from None
    chapters = dict(texts)  # what the back matter collects from: the written chapters only
    for name in book.chapters:
        if name in backmatter.GENERATED:
            texts[name] = backmatter.generate(name, chapters, known_files)
    texts = {name: texts[name] for name in book.chapters if name != "contents"}
    body = "\n".join(
        contents(book, texts) if name == "contents" else texts[name] for name in book.chapters
    )
    running = html.escape(book.running).replace('"', '\\"')
    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{html.escape(book.title)}</title>
<link rel="stylesheet" href="../shared/book.css"><link rel="stylesheet" href="../shared/code.css">
<style>@page :left {{ @top-left {{ content: "{running}"; }} }}</style>
<script>
window.PagedConfig = {{
  auto: true,
  before: () => window.kyaKeepHeadings(),
  after: () => {{ window.__pagedDone = true; }},
}};
</script>
<script src="../shared/keep.js"></script>
<script src="../vendor/paged.polyfill.js"></script>
</head><body>
{body}
</body></html>
"""
    BUILD.mkdir(exist_ok=True)
    out = BUILD / f"{book.pdf.stem}.html"
    out.write_text(page, encoding="utf-8", newline="\n")
    return out


def repair_outline(pdf_path: Path, page_html: str) -> int:
    """Put each bookmark's real title back. Chrome builds the outline from the printed lines, so
    a heading that wraps loses the space at the break ("Gateway signatureverification")."""
    from pypdf import PdfWriter
    from pypdf.generic import NameObject, TextStringObject

    headings = [
        re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html.unescape(m.group(1)))).strip()
        for m in re.finditer(r"<h[1-6][^>]*>(.*?)</h[1-6]>", page_html, flags=re.S)
    ]
    real = {re.sub(r"\s+", "", h): h for h in headings}
    writer = PdfWriter(clone_from=str(pdf_path))
    fixed = 0
    stack = (
        [writer.root_object["/Outlines"].get("/First")] if "/Outlines" in writer.root_object else []
    )
    while stack:
        node = stack.pop()
        while node is not None:
            item = node.get_object()
            title = str(item.get("/Title", ""))
            right = real.get(re.sub(r"\s+", "", title))
            if right is not None and right != title:
                item[NameObject("/Title")] = TextStringObject(right)
                fixed += 1
            if "/First" in item:
                stack.append(item["/First"])
            node = item.get("/Next")
    if fixed:
        with pdf_path.open("wb") as out:
            writer.write(out)
    return fixed


def print_pdf(html_path: Path, pdf_path: Path) -> None:
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    from playwright.sync_api import sync_playwright

    with serve_learn() as base, sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("requestfailed", lambda r: errors.append(f"failed to load {r.url}"))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.goto(url_of(html_path, base), wait_until="load")
        for _ in range(180):  # up to 15 minutes, checking for errors every 5 seconds
            try:
                page.wait_for_function("window.__pagedDone === true", timeout=5_000)
                break
            except PlaywrightTimeout:
                if errors:
                    break
        else:
            errors.append("Paged.js didn't finish within 15 minutes")
        if errors:
            raise BuildError("the page reported errors:\n  " + "\n  ".join(errors[:20]))
        pdf_path.parent.mkdir(parents=True, exist_ok=True)
        page.pdf(
            path=str(pdf_path),
            prefer_css_page_size=True,
            print_background=True,
            outline=True,
            tagged=True,
        )
        browser.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the KYA learning books.")
    parser.add_argument("--book", required=True, help="0, 1, 2, or sheet (the component sheet)")
    parser.add_argument(
        "--only", nargs="*", default=[], help="build only these chapters (to _tools/build/)"
    )
    parser.add_argument("--png", help="also render every page to PNG files in this folder")
    parser.add_argument("--spreads", action="store_true", help="with --png: two pages per image")
    parser.add_argument(
        "--allow-unpinned-captures",
        action="store_true",
        help="drafts only: accept captures from another commit",
    )
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        book = load_book(args.book, args.only)
        print(f"Book {book.key}: {book.title}, at commit {pin()[:7]}")
        wanted = figures_named(book) if args.only else None
        render_diagrams([book.folder / "diagrams"], wanted)
        render_charts([book.folder / "charts"], wanted)
        html_path = assemble(book, args.allow_unpinned_captures)
        print(f"  assembled {html_path.relative_to(LEARN)}")
        findings = checks.leak_scan(html_path.read_text(encoding="utf-8"), git_show, git_ls)
        for severity, message in findings:
            print(f"  leak scan {severity}: {message}")
        if any(severity == "error" for severity, _ in findings):
            raise BuildError("the leak scan found something that must not be printed")
        print_pdf(html_path, book.pdf)
        fixed = repair_outline(book.pdf, html_path.read_text(encoding="utf-8"))
        if fixed:
            print(f"  bookmarks repaired: {fixed} (a space lost where a heading wraps)")
        report = checks.check_pdf(
            book.pdf, expect_bookmarks=checks.chapter_titles(html_path.read_text(encoding="utf-8"))
        )
        for line in report.lines:
            print(f"  {line}")
        if args.png:
            checks.render_pngs(book.pdf, Path(args.png), spreads=args.spreads)
        print(f"  wrote {book.pdf}")
        return 1 if report.failed else 0
    except BuildError as error:
        print(f"BUILD STOPPED: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
