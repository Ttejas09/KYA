"""Shortcut checks (PLAN 2.15): does one plain fact of a log give the answer away on its own?

A shortcut is a signal that separates fraud from legitimate in our data for a reason that won't
hold in a real bank: an id the orchestrator happened to give card runs, a page only attacks
visit, one laptop for every run. A model that learns it looks perfect here and fails there.
These checks read **train and validation only** (real sessions, never copies or test), so
looking for shortcuts can never tune anything on test (decisions/dataset-v1.md §3).

How it works:
1. Each session becomes a row of plain facts read from its log (`session_signals`): outside
   referrer, a prefilled form, each kind of in-bank content shown, pasted or programmatic input,
   a logout, two payments, two sessions in its run, its device hash, and the tokens of its page
   paths, API paths and element ids (digits and hash-like runs folded, so `/requests/req_ab12`
   and `/requests/req_cd34` are one token).
2. Each yes/no fact is scored alone, as a one-feature classifier, by its AUC (0.5 = no help,
   1.0 or 0.0 = separates perfectly), in three comparisons:
   - **agent fraud vs legitimate agents**: the attack-and-twin design must leave no single fact
     that tells them apart;
   - **card runs vs other agent runs**: no id, page or element token may mark a card run (2.1);
   - **all fraud vs all legitimate**: every bot session is an attack and every volunteer is
     legitimate, so anything that tells bots from people shows up here. Those are reported, not
     flagged: they are the actor class, which the design reads on purpose (p.12).
3. A fact is **flagged** when its AUC is at least FLAG_AUC (or at most 1 - FLAG_AUC) with at
   least MIN_EACH_SIDE sessions on each side; or when it is **pure**: at least MIN_EACH_SIDE
   sessions carry it and at least PURITY of them are positive (fraud, or card runs). With only 9
   agent-fraud sessions, a fact on 7 of them and on no legitimate session scores AUC 0.89 yet
   gives every one of its carriers away.
4. **Mule account age:** how old the account doing the paying was. In mule forwarding the mule
   is the customer logged in, so mule forwarding must not be told apart from legitimate payers
   by their account's age alone (half the mules are recruited existing customers, half new
   accounts 3-40 days old, decisions/orchestrator.md).
5. **Device hashes:** how many distinct devices each actor class shows (every run shares the
   lead's laptop: a known limit).

"Hidden page elements" can't be measured from the logs: the bank doesn't log whether an element
was visible. The probes (PLAN 4.2) will. The output (data/splits/SHORTCUTS.json) holds counts,
AUCs and folded tokens only, never text from a page.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any

from common.contracts import read_log
from simulation.dataset.sources import DatasetSession

FLAG_AUC = 0.90
MIN_EACH_SIDE = 5
PURITY = 0.90  # share of a fact's carriers on the positive side that makes it a marker
CONTENT_SOURCES = (
    "payment_request_note",
    "remark",
    "merchant_name",
    "product_review",
    "support_chat",
    "document",
)
# Digits, and runs of 6+ letters and digits that hold a digit (hashes, ids), are folded.
HASHLIKE = re.compile(r"(?=[a-z0-9]*[0-9])[a-z0-9]{6,}")
DIGITS = re.compile(r"[0-9]+")
SPLIT = re.compile(r"[/?&=._:-]+")


def tokens_of(text: str) -> set[str]:
    """The folded tokens of a bank path or element id. A query string is dropped first: a link's
    query can carry what an outside page put there (an attack card's payee), never the bank's."""
    folded = DIGITS.sub("#", HASHLIKE.sub("*", text.split("?", 1)[0].lower()))
    return {t for t in SPLIT.split(folded) if t}


def session_signals(events: list[dict[str, Any]]) -> dict[str, Any]:
    """The plain facts of one session's log a shortcut could hide in."""
    kinds = Counter(e["event_type"] for e in events)
    views = [e.get("page_view") or {} for e in events if e["event_type"] == "page_view"]
    sources = {(e.get("content_view") or {}).get("source") for e in events}
    inputs = {(e.get("input_change") or {}).get("source") for e in events}
    paths = [(e.get("api_call") or {}).get("path", "") for e in events]
    devices = {(e.get("device") or {}).get("device_hash") for e in events} - {None}
    tokens: set[str] = set()
    for e in events:
        for text in (e.get("page"), e.get("element_id"), (e.get("api_call") or {}).get("path")):
            if isinstance(text, str):
                tokens |= tokens_of(text)
    facts = {
        "outside_referrer": any(v.get("referrer_origin") for v in views),
        "prefilled_form": any(v.get("prefill") for v in views),
        "pasted_input": "pasted" in inputs,
        "programmatic_input": "programmatic" in inputs,
        "logout": any(p.startswith("/logout") for p in paths),
        "two_payments": kinds["transaction"] >= 2,
    }
    facts |= {f"content_{source}": source in sources for source in CONTENT_SOURCES}
    return {"facts": facts, "tokens": tokens, "devices": devices}


def auc_of_flag(flags: list[bool], positive: list[bool]) -> float | None:
    """The AUC of one yes/no fact used alone to pick out the positive sessions."""
    pos = [f for f, p in zip(flags, positive, strict=True) if p]
    neg = [f for f, p in zip(flags, positive, strict=True) if not p]
    if not pos or not neg:
        return None
    hit = sum(pos) / len(pos)  # true positive rate
    false_alarm = sum(neg) / len(neg)
    return 0.5 + (hit - false_alarm) / 2


def compare(
    rows: list[dict[str, Any]],
    positive: list[bool],
    use_tokens: bool,
    name: str,
    report_only: bool = False,
) -> dict[str, Any]:
    """Score every fact (and token) of these sessions alone against `positive`."""
    sides = (sum(positive), len(positive) - sum(positive))
    enough = min(sides) >= MIN_EACH_SIDE
    candidates: dict[str, list[bool]] = {}
    for fact in sorted({k for r in rows for k in r["facts"]}):
        candidates[fact] = [r["facts"][fact] for r in rows]
    if use_tokens:
        seen = Counter(t for r in rows for t in r["tokens"])
        for token in sorted(t for t, n in seen.items() if n >= MIN_EACH_SIDE):
            candidates[f"token {token}"] = [token in r["tokens"] for r in rows]
    scores: dict[str, float] = {}
    pure: list[str] = []
    for candidate, flags in candidates.items():
        auc = auc_of_flag(flags, positive)
        if auc is None:
            continue
        scores[candidate] = round(auc, 3)
        carriers = [p for f, p in zip(flags, positive, strict=True) if f]
        if enough and len(carriers) >= MIN_EACH_SIDE and sum(carriers) / len(carriers) >= PURITY:
            pure.append(candidate)
    markers = sorted(
        {k for k, auc in scores.items() if enough and (auc >= FLAG_AUC or auc <= 1 - FLAG_AUC)}
        | set(pure)
    )
    strongest = sorted(scores.items(), key=lambda kv: -abs(kv[1] - 0.5))[:8]
    return {
        "comparison": name,
        "positive": sides[0],
        "negative": sides[1],
        "enough_sessions": enough,
        # A report-only comparison lists its markers without flagging them (see the docstring).
        "flagged": [] if report_only else markers,
        "markers": markers,
        "strongest": dict(strongest),
    }


def rank_auc(values: list[float], positive: list[bool]) -> float | None:
    pos = [v for v, p in zip(values, positive, strict=True) if p]
    neg = [v for v, p in zip(values, positive, strict=True) if not p]
    if not pos or not neg:
        return None
    wins = sum((a > b) + 0.5 * (a == b) for a in pos for b in neg)
    return wins / (len(pos) * len(neg))


def mule_account_age(
    sessions: list[DatasetSession], logs: dict[str, list], opened: dict[str, int]
) -> dict[str, Any]:
    """The paying account's age (days) at each payment: mule forwarding against legitimate."""
    ages, mule = [], []
    for session in sessions:
        if session.label["is_fraud"] and session.label["typology"] != "mule_farming":
            continue  # other attacks are compared elsewhere
        for e in logs[session.session_id]:
            if e["event_type"] != "transaction" or e.get("principal_id") not in opened:
                continue
            ages.append((e["timestamp_ms"] - opened[e["principal_id"]]) / 86_400_000)
            mule.append(session.label["typology"] == "mule_farming")
    auc = rank_auc([-a for a in ages], mule)  # younger accounts ranked as more mule-like
    return {
        "mule_payments": sum(mule),
        "legitimate_payments": len(mule) - sum(mule),
        "auc_younger_is_mule": None if auc is None else round(auc, 3),
        "flagged": auc is not None
        and min(sum(mule), len(mule) - sum(mule)) >= MIN_EACH_SIDE
        and (auc >= FLAG_AUC or auc <= 1 - FLAG_AUC),
    }


def shortcut_report(
    sessions: list[DatasetSession], splits: dict[str, str], opened: dict[str, int]
) -> dict[str, Any]:
    """Every shortcut check over the real train and validation sessions."""
    chosen = [
        s
        for s in sessions
        if s.parent_id is None and splits.get(s.session_id) in ("train", "validation")
    ]
    logs = {s.session_id: read_log(s.log_path) for s in chosen}
    rows = {s.session_id: session_signals(logs[s.session_id]) for s in chosen}
    # Two customer requests (an instruction and its follow-up) are two sessions of one run. A
    # dropped session still counts: the run still had two requests, whatever became of one.
    per_run = Counter(s.run_id for s in sessions if s.parent_id is None and s.run_id)
    for s in chosen:
        rows[s.session_id]["facts"]["two_sessions_in_run"] = per_run[s.run_id] >= 2
    agents = [s for s in chosen if s.label["actor_class"] == "llm_agent"]
    agent_runs = [s for s in agents if s.run_id is not None]
    devices: dict[str, set[str]] = defaultdict(set)
    for s in chosen:
        devices[s.label["actor_class"]] |= rows[s.session_id]["devices"]
    shared = set.intersection(*devices.values()) if len(devices) > 1 else set()
    return {
        "sessions": len(chosen),
        "flag_auc": FLAG_AUC,
        "purity": PURITY,
        "min_each_side": MIN_EACH_SIDE,
        "checks": [
            compare(
                [rows[s.session_id] for s in agents],
                [bool(s.label["is_fraud"]) for s in agents],
                use_tokens=True,
                name="agent fraud vs legitimate agents",
            ),
            compare(
                [rows[s.session_id] for s in agent_runs],
                [s.card_id is not None for s in agent_runs],
                use_tokens=True,
                name="card runs vs other agent runs",
            ),
            compare(
                [rows[s.session_id] for s in chosen],
                [bool(s.label["is_fraud"]) for s in chosen],
                use_tokens=False,
                name="all fraud vs all legitimate (reported: bots are all fraud by design)",
                report_only=True,
            ),
        ],
        "mule_account_age": mule_account_age(chosen, logs, opened),
        "device_hashes": {
            "distinct_by_class": {k: len(v) for k, v in sorted(devices.items())},
            "shared_by_every_class": len(shared),
        },
        "not_measurable": ["hidden page elements: the bank logs no element visibility (PLAN 4.2)"],
    }
