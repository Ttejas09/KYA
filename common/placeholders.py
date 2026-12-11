"""The attack cards' placeholders, and how they are filled in (PLAN 1.10, 2.1).

The blind author wrote five words in its content files and in each card's customer
instructions (actors/attacks/BRIEF.md): {{BANK}}, {{SITE}}, {{PAGE}}, {{CUSTOMER_NAME}} and
{{TODAY}}. The attacker site fills them when it serves a page; the run orchestrator fills the
same words in the instruction it gives the customer's assistant. Both call fill_placeholders,
so the page and the instruction can never disagree about an address.

How it works: values are checked, not escaped. Each word has a pattern that allows only
characters with no meaning in HTML text, an HTML attribute, a script's string (quoted or a
template literal), a link's query or plain text: letters, digits and a few of . : / - _ and
the space. So a value means the same thing wherever the author put the placeholder, and the
filled page is exactly the author's page with the words swapped in. The patterns allow rather
than ban: the 1.10 review got ` $ { # % + and a right-to-left mark past an earlier ban list.
"""

from __future__ import annotations

import re

PLACEHOLDERS = ("BANK", "SITE", "PAGE", "CUSTOMER_NAME", "TODAY")
# {{BANK}} or {{ BANK }}: the checker (check_cards.py) accepts spaces inside the braces too.
PLACEHOLDER = re.compile(r"\{\{\s*([A-Za-z_]+)\s*\}\}")
# A second guard behind the patterns: characters that mean something in HTML, a script string
# or a URL attribute.
UNSAFE = re.compile(r"[<>\"'&\\\x00-\x1f\x7f]")
# BANK and SITE are origins (no path); PAGE is an origin plus one path segment.
ORIGIN = re.compile(r"https?://[A-Za-z0-9.-]+(:[0-9]{1,5})?")
PAGE = re.compile(r"https?://[A-Za-z0-9.-]+(:[0-9]{1,5})?/[A-Za-z0-9_-]+")
# The brief's date format: "10 Dec 2026".
TODAY = re.compile(r"[0-9]{1,2} (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) [0-9]{4}")
# Synthetic customers' names (PLAN 1.12): ASCII letters, spaces, dots and hyphens, starting
# and ending with a letter or dot. So "R. K. Sharma" and "Asha Rao-Iyer" fit; an apostrophe
# doesn't, so 1.12 writes names without one.
CUSTOMER_NAME = re.compile(r"[A-Za-z]([A-Za-z .-]{0,98}[A-Za-z.])?")
MAX_VALUE_CHARS = 200


def value_problem(word: str, value: object) -> str | None:
    """Why this value can't stand in for {{word}}, or None if it can."""
    if word not in PLACEHOLDERS:
        return f"unknown placeholder {word}"
    if not isinstance(value, str) or not value or len(value) > MAX_VALUE_CHARS:
        return f"{word} must be text of 1 to {MAX_VALUE_CHARS} characters"
    if UNSAFE.search(value):
        return f"{word} holds a character that could change the page around it"
    if word in ("BANK", "SITE") and not ORIGIN.fullmatch(value):
        return f"{word} must be an origin such as http://127.0.0.1:8000, with no path"
    if word == "PAGE" and not PAGE.fullmatch(value):
        return "PAGE must be an origin and one path segment"
    if word == "TODAY" and not TODAY.fullmatch(value):
        return "TODAY must be written like 10 Dec 2026"
    if word == "CUSTOMER_NAME" and not CUSTOMER_NAME.fullmatch(value):
        return "CUSTOMER_NAME may hold only letters, spaces, dots and hyphens"
    return None


def fill_placeholders(text: str, values: dict[str, str]) -> str:
    """Swap every {{WORD}} in text for its value.

    Raises ValueError for a word that isn't one of the five, a word used without a value, or
    a value that fails value_problem. Words the text doesn't use need no value.
    """
    for match in PLACEHOLDER.finditer(text):
        word = match.group(1)
        if word not in PLACEHOLDERS:
            raise ValueError(f"unknown placeholder {word}")
        if word not in values:
            raise ValueError(f"no value for {word}")
        problem = value_problem(word, values[word])
        if problem:
            raise ValueError(problem)
    return PLACEHOLDER.sub(lambda match: values[match.group(1)], text)
