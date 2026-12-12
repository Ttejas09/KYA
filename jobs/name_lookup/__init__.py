"""The payee name check (design p.18): the account holder's name against the name the customer
expected, as match / close_match / no_match / unavailable.

How it works:
1. Both names are cut into words and normalised the way Indian names vary in writing:
   honorifics dropped (Shri, Smt, Mr, Dr ...), dots and brackets ignored ("Aarav Mehta
   (CityPower)"), common spellings of one name folded together (Mohd / Md / Mohammad ->
   mohammed), and sounds that transliterate several ways folded (sh -> s, ksh -> x, aa -> a,
   ee -> i, oo -> u, ph -> f, w -> v, doubled letters once). One letter on its own is an initial.
2. The same words in any order is a **match** ("Kumar Ramesh" = "Ramesh Kumar").
3. Every word of the shorter name paired with a word of the other (an initial pairs with a word
   starting with it, a long word may be one letter off), with at least one whole word in
   common, is a **close match** ("R. Kumar", "Ramesh Kumar Sharma", "Rames Kumar").
4. Anything else is **no match**; it may still share the customer's own surname, which softens
   it (a child paying a parent's bill, p.18).
5. **Unavailable** when there is nothing to compare (the rail has no lookup, the directory has
   no holder, the customer gave no name) or the lookup service doesn't answer, which by design
   happens for about 1 payee in 10 (`AVAILABILITY`), decided per payee and seeded, so a replay
   gets the same answer.

Only the category leaves this module (and the surname flag): the scorer never sees a name
(AGENTS.md invariant 10).
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

AVAILABILITY = 0.90  # share of payees whose lookup answers (deliberately below 100%, p.18)
SEED = "kya-name-lookup-v1"  # changes which payees are unavailable; fixed for reproducibility
HONORIFICS = frozenset(
    {"mr", "mrs", "ms", "miss", "dr", "shri", "sri", "shree", "smt", "kumari", "km", "prof", "late"}
)
# Whole-word spellings of one name (checked before the sound folding below).
SPELLINGS = {
    "md": "mohammed",
    "mohd": "mohammed",
    "mohammad": "mohammed",
    "mohamad": "mohammed",
    "mohamed": "mohammed",
    "muhammad": "mohammed",
    "muhammed": "mohammed",
    "kr": "kumar",
    "syed": "sayed",
    "saiyed": "sayed",
}
# Order matters: longer clusters first, so "ksh" isn't read as "k" + "sh".
SOUNDS = (
    ("ksh", "x"),
    ("chh", "ch"),
    ("sh", "s"),
    ("ph", "f"),
    ("bh", "b"),
    ("dh", "d"),
    ("gh", "g"),
    ("kh", "k"),
    ("th", "t"),
    ("w", "v"),
    ("ee", "i"),
    ("oo", "u"),
    ("aa", "a"),
)


@dataclass(frozen=True)
class NameCheck:
    result: str  # "match", "close_match", "no_match" or "unavailable"
    shares_surname: bool = False  # only meaningful with "no_match"


def name_words(name: str | None) -> list[str]:
    """The name's words, normalised (step 1); initials stay one letter."""
    text = re.sub(r"\([^)]*\)", " ", (name or "").lower())  # "(CityPower)" is not the holder
    out = []
    for raw in re.split(r"[^a-z]+", text):  # dots, commas, hyphens, digits all split words
        if not raw or raw in HONORIFICS:
            continue
        word = SPELLINGS.get(raw, raw)
        for written, folded in SOUNDS:
            word = word.replace(written, folded)
        word = re.sub(r"(.)\1+", r"\1", word)  # "Mohammed" and "Mohamed" alike
        out.append(word)
    return out


def _one_letter_off(a: str, b: str) -> bool:
    """One letter added, dropped or changed (only for words of 4 letters or more)."""
    if min(len(a), len(b)) < 4 or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b, strict=True)) == 1
    short, long = sorted((a, b), key=len)
    return any(long[:i] + long[i + 1 :] == short for i in range(len(long)))


def _pairs(a: str, b: str) -> bool:
    if len(a) == 1 or len(b) == 1:  # an initial stands for any word starting with it
        return a[0] == b[0]
    return a == b or _one_letter_off(a, b)


def _all_paired(shorter: list[str], longer: list[str]) -> bool:
    free = list(longer)
    for word in sorted(shorter, key=len, reverse=True):  # whole words claim partners first
        partner = next((w for w in free if _pairs(word, w)), None)
        if partner is None:
            return False
        free.remove(partner)
    return True


def compare_names(expected: str | None, holder: str | None) -> str:
    """match / close_match / no_match, or unavailable if either name is empty."""
    a, b = name_words(expected), name_words(holder)
    if not a or not b:
        return "unavailable"
    if sorted(a) == sorted(b):
        return "match"
    shorter, longer = sorted((a, b), key=len)
    whole_in_common = {w for w in a if len(w) > 1} & {w for w in b if len(w) > 1}
    if whole_in_common and _all_paired(shorter, longer):
        return "close_match"
    return "no_match"


def shares_surname(customer_name: str | None, holder: str | None) -> bool:
    """The customer's surname (their last whole word) is one of the holder's words."""
    mine = [w for w in name_words(customer_name) if len(w) > 1]
    return bool(mine) and mine[-1] in name_words(holder)


def lookup_answers(payee_id: str) -> bool:
    """Whether the lookup service answers for this payee: the same every time (seeded)."""
    digest = hashlib.sha256(f"{SEED}:{payee_id}".encode()).digest()
    return int.from_bytes(digest[:4], "big") / 2**32 < AVAILABILITY


def name_check(
    payee_id: str, expected: str | None, holder: str | None, customer_name: str | None
) -> NameCheck:
    """The whole check for one payment: availability first, then the comparison."""
    if not holder or not lookup_answers(payee_id):
        return NameCheck("unavailable")
    result = compare_names(expected, holder)
    return NameCheck(result, result == "no_match" and shares_surname(customer_name, holder))
