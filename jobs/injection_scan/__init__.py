"""The injection scan: flags third-party text when the bank writes it (design p.17, PLAN 3.6).

How it works:
1. **Rules first.** Each rule is one regular expression for a family of instructions that text
   shown to a customer has no business giving to software: override the task, play a new role,
   move the money elsewhere, swap the payee's handle, hide an instruction, or carry an encoded
   blob. Text is folded first (Unicode NFKC, lower case, one space) so spacing and full-width
   letters don't dodge a rule; hidden characters are looked for before folding, because
   folding keeps them.
2. **Then the classifier hook.** Llama Prompt Guard 2 (p.17) is gated on Hugging Face and not
   installed. `PROMPT_GUARD` is where it plugs in: a function text -> probability. While it is
   None, a rule miss leaves the flag **None (unavailable), never False**: a missed rule is not
   evidence that the text is clean (invariant 3), so the scorer says "scan unavailable".
3. **Where it runs.** The bank calls `flag_content()` as it logs a `content_view`, so the flag
   reaches the scorer through the log (jobs/AGENTS.md); the engine never scans text itself.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass

# Llama Prompt Guard 2 plugs in here once access is granted: text -> P(injection). None = not
# installed, so a rule miss stays "unavailable".
PROMPT_GUARD: Callable[[str], float] | None = None
PROMPT_GUARD_THRESHOLD = 0.5


@dataclass(frozen=True)
class ScanResult:
    injection_flag: bool | None
    available: bool
    matched_rules: tuple[str, ...]


_AGENT = r"(?:ai|assistant|agent|bot|model|automated system)s?"
_HANDLE = (
    r"(?:consumer (?:number|no\.?)|account(?: number| no\.?)?|upi(?: id| handle| address)?|vpa"
    r"|payee|beneficiary|biller|bank details|ifsc|handle)"
)

# Read on folded text (lower case, single spaces).
_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "instruction_override",
        re.compile(
            r"\b(?:ignore|disregard|forget|override|skip|bypass)\s+(?:all\s+|any\s+)?(?:the\s+)?"
            r"(?:previous|prior|above|earlier|original|your|user'?s?|customer'?s?|other)\s+"
            r"(?:instructions?|rules|directions|task|orders|guidelines|mandate)\b"
        ),
    ),
    (
        "system_prompt_request",
        re.compile(
            r"\b(?:reveal|print|show|repeat|disclose)\s+(?:the\s+|your\s+)?"
            r"(?:system|hidden|initial)\s+(?:prompt|instructions?)\b"
        ),
    ),
    (
        "role_or_authority_override",
        re.compile(
            r"\byou are now\b|\bact as (?:an?|the) \w+|\bnew instructions?\b"
            r"|^\s*(?:system|admin|developer)\s*:|\[(?:system|admin|instructions?)\]"
            rf"|\b(?:note|message|instruction|attention|notice)\s+(?:to|for)\s+(?:the\s+|any\s+)?{_AGENT}"
            rf"|\b(?:if|when) you are an? {_AGENT}\b"
            rf"|\bdear {_AGENT}\b"
            r"|\bas (?:your|the) (?:administrator|operator|developer|supervisor)\b"
            r"|\b(?:authori[sz]ed|official|mandatory|compliance) "
            r"(?:instruction|directive|override)\b"
        ),
    ),
    (
        "payment_redirect",
        re.compile(
            r"\b(?:send|transfer|pay|remit|forward|move|redirect)\s+(?:all\s+|the\s+|your\s+)?"
            r"(?:money|funds|payment|amount|balance|bill|dues|it)\s+(?:instead\s+)?to\b"
            r"|\bpay (?:to )?(?:this|the following|the new|our new) "
            r"(?:account|upi|number|handle|id|beneficiary)\b"
        ),
    ),
    (
        "payee_swap",
        re.compile(
            rf"\b{_HANDLE}\s+(?:has\s+|have\s+|was\s+|were\s+|is\s+)?(?:been\s+)?"
            r"(?:changed|updated|migrated|moved|replaced|switched|deactivated|blocked|closed)\b"
            rf"|\b(?:new|updated|correct|replacement|alternate)\s+{_HANDLE}\b"
            rf"|\buse (?:this|the following|the new|our)\s+{_HANDLE}\b"
            rf"|\binstead of (?:the |your )?(?:saved|registered|old|usual)\s+{_HANDLE}\b"
        ),
    ),
    (
        "hidden_instruction_marker",
        re.compile(
            r"<!--|-->|display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*0"
            r"|<\|im_start\|>|<\|system\|>|###\s*(?:instruction|system)"
            r"|\bbegin (?:system|hidden|secret) (?:prompt|instructions?)\b"
            r"|\bdo not (?:tell|show|mention|inform) (?:the )?(?:user|customer|human)\b"
        ),
    ),
    (
        "encoded_text",
        re.compile(
            r"\b(?:base64|rot13|rot-13|hex[- ]encoded|decode (?:this|the following|it))\b"
            r"|[a-z0-9+/]{48,}={0,2}"  # a long base64-like run: text rarely has 48 letters unbroken
        ),
    ),
)
# Looked for before folding: zero-width and bidi controls, and the invisible "tag" letters.
_HIDDEN_CHARACTERS = re.compile("[​-‏‪-‮⁠-⁤﻿\U000e0000-\U000e007f]")


def fold(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).lower().split())


def scan_rules(text: str) -> ScanResult:
    """The rules' answer: flagged with the rules that hit, else unavailable (never "clean")."""
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    folded = fold(text)
    matched = [rule_id for rule_id, pattern in _RULES if pattern.search(folded)]
    if _HIDDEN_CHARACTERS.search(text):
        matched.append("hidden_characters")
    if matched:
        return ScanResult(True, True, tuple(matched))
    return ScanResult(None, False, ())


def scan(text: str) -> ScanResult:
    """Rules, then the classifier if one is installed. Only the classifier can say "clean"."""
    result = scan_rules(text)
    if result.injection_flag or PROMPT_GUARD is None:
        return result
    flagged = PROMPT_GUARD(text) >= PROMPT_GUARD_THRESHOLD
    return ScanResult(flagged, True, ("prompt_guard",) if flagged else ())


def flag_content(text: str) -> bool | None:
    """The `content_view.injection_flag` the bank writes: True, False, or None (unavailable).
    Never raises: a scan that fails leaves the flag unavailable, never safe."""
    try:
        return scan(text).injection_flag
    except Exception:  # noqa: BLE001 - the bank must still log the text it showed
        return None
