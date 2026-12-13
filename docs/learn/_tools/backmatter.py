"""Back matter the build collects from the chapters, so it can never disagree with them.

Each function takes the assembled chapters (name -> HTML, in book order) and returns one
section. A book asks for them by name in book.toml's chapter list:

    glossary        every <dfn data-gloss="definition">term</dfn>; the first definition is kept
    decision-index  every decision box: its question, its kind, its chapter
    file-index      every repo file a chapter quotes or names in <code>, with the chapters
    commands        every command shown in a "Try it" capture, with the chapter it is run in
    not-computed    every paragraph that starts "Not computed:"
    limits          every element with class="limit" (a known limit stated in a chapter)
"""

from __future__ import annotations

import html
import re
from collections.abc import Callable

GENERATED = ("glossary", "decision-index", "file-index", "commands", "not-computed", "limits")


def _plain(fragment: str) -> str:
    text = re.sub(r"<wbr>", "", fragment)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def _chapter_label(text: str) -> tuple[str, str]:
    """(anchor, "1.9 Gateway signature verification") from a chapter's first h1."""
    m = re.search(r'<p class="step-id">(.*?)</p>\s*<h1 id="([^"]+)"[^>]*>(.*?)</h1>', text, re.S)
    if m:
        return m.group(2), f"{_plain(m.group(1))} {_plain(m.group(3))}".strip()
    m = re.search(r'<h1 id="([^"]+)"[^>]*>(.*?)</h1>', text, re.S)
    return (m.group(1), _plain(m.group(2))) if m else ("", "")


def _section(anchor: str, title: str, intro: str, body: str) -> str:
    return (
        f'<section class="front back"><h1 id="{anchor}">{html.escape(title)}</h1>'
        f'<p class="lede">{intro}</p>{body}</section>'
    )


def _where(anchor: str, label: str) -> str:
    return f'<a href="#{html.escape(anchor)}">{html.escape(label)}</a>'


def glossary(texts: dict[str, str]) -> str:
    terms: dict[str, tuple[str, str, str]] = {}
    for text in texts.values():
        anchor, label = _chapter_label(text)
        for m in re.finditer(r'<dfn\b[^>]*data-gloss="([^"]+)"[^>]*>(.*?)</dfn>', text, re.S):
            term = _plain(m.group(2))
            key = term.lower()
            if key not in terms:
                terms[key] = (term, html.unescape(m.group(1)), _where(anchor, label))
    rows = "".join(
        f"<dt>{html.escape(term)}</dt>"
        f"<dd>{html.escape(meaning)} <span class='seen'>{where}</span></dd>"
        for term, meaning, where in (terms[k] for k in sorted(terms))
    )
    return _section(
        "glossary",
        "Glossary",
        "Every term the chapters define, in the words of the chapter that first uses it.",
        f'<dl class="glossary">{rows}</dl>',
    )


KIND_WORDS = {"design": "The design says", "we": "We decided", "lead": "The lead chose"}


def decision_index(texts: dict[str, str]) -> str:
    rows = []
    for text in texts.values():
        anchor, label = _chapter_label(text)
        for m in re.finditer(
            r'<aside class="box decision"[^>]*data-title="([^"]+)"[^>]*>(.*?)</aside>', text, re.S
        ):
            kinds = re.findall(r'<span class="kind (design|we|lead)">', m.group(2))
            kind = ", ".join(dict.fromkeys(KIND_WORDS[k] for k in kinds)) or "not labelled"
            rows.append(
                f"<tr><td>{html.escape(html.unescape(m.group(1)))}</td><td>{kind}</td>"
                f"<td>{_where(anchor, label)}</td></tr>"
            )
    table = (
        '<table class="compact index"><thead><tr><th>Decision</th><th>Kind</th>'
        f"<th>Chapter</th></tr></thead><tbody>{''.join(rows)}</tbody></table>"
    )
    return _section(
        "decision-index",
        "Decision index",
        "Every decision record in this book, with who made it.",
        table,
    )


def file_index(texts: dict[str, str], known_files: set[str]) -> str:
    seen: dict[str, list[str]] = {}
    for text in texts.values():
        anchor, label = _chapter_label(text)
        for m in re.finditer(r"<code>(.*?)</code>", text, re.S):
            candidate = _plain(m.group(1)).split(":")[0]
            if candidate in known_files:
                where = _where(anchor, label)
                if where not in seen.setdefault(candidate, []):
                    seen[candidate].append(where)
    rows = "".join(
        f"<tr><td><code>{html.escape(path)}</code></td><td>{', '.join(where)}</td></tr>"
        for path, where in sorted(seen.items())
    )
    table = (
        '<table class="compact index"><thead><tr><th>File</th><th>Where</th></tr></thead>'
        f"<tbody>{rows}</tbody></table>"
    )
    return _section(
        "file-index", "File index", "Every repository file this book quotes or names.", table
    )


def commands(texts: dict[str, str]) -> str:
    seen: dict[str, list[str]] = {}
    for text in texts.values():
        anchor, label = _chapter_label(text)
        for m in re.finditer(r'<p class="cmd">(.*?)</p>', text, re.S):
            command = _plain(m.group(1))
            where = _where(anchor, label)
            if where not in seen.setdefault(command, []):
                seen[command].append(where)
    rows = "".join(
        f"<tr><td><code>{html.escape(command)}</code></td><td>{', '.join(where)}</td></tr>"
        for command, where in seen.items()
    )
    table = (
        '<table class="compact index"><thead><tr><th>Command</th><th>Shown in</th></tr></thead>'
        f"<tbody>{rows}</tbody></table>"
    )
    return _section(
        "commands",
        "Command sheet",
        "Every command this book runs, in the order it first appears. Each was run for real at "
        "the pinned commit; its output is in the chapter.",
        table,
    )


def _collected(texts: dict[str, str], pattern: str) -> str:
    items = []
    for text in texts.values():
        anchor, label = _chapter_label(text)
        for m in re.finditer(pattern, text, re.S):
            items.append(
                f"<li>{m.group(1).strip()} <span class='seen'>{_where(anchor, label)}</span></li>"
            )
    return f'<ul class="collected">{"".join(items)}</ul>'


def not_computed(texts: dict[str, str]) -> str:
    return _section(
        "not-computed",
        "Not computed",
        "Every number a chapter could not give, and why. Nothing here was estimated.",
        _collected(texts, r"<p>\s*Not computed:\s*(.*?)</p>"),
    )


def limits(texts: dict[str, str]) -> str:
    return _section(
        "limits",
        "Known limits",
        "Every limit the chapters state, where the design or our build falls short on purpose.",
        _collected(texts, r'<(?:p|li) class="limit">(.*?)</(?:p|li)>'),
    )


def generate(name: str, texts: dict[str, str], known_files: Callable[[], set[str]]) -> str:
    if name == "glossary":
        return glossary(texts)
    if name == "decision-index":
        return decision_index(texts)
    if name == "file-index":
        return file_index(texts, known_files())
    if name == "commands":
        return commands(texts)
    if name == "not-computed":
        return not_computed(texts)
    if name == "limits":
        return limits(texts)
    raise ValueError(name)
