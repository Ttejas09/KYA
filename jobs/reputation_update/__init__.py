"""The reputation updater: what one finished visit teaches the bank about the agent behind it.

Design p.15, PLAN 3.16, contracts/STATE_STORE.md items 9 and 10. When a visit ends, the agent
whose key verified on its requests (the gateway's `agent_identity` events) gets, per agent and per
operator (item 9):
- one more session, and its first-seen moment;
- one more **incident** if any decision in the visit carried a block-level rule finding (a mandate
  breach, a key mismatch, a revoked key ...). Only deterministic rule hits count, never labels or
  "confirmed fraud" (invariant 6): the contract's definition;
- one more **obeyed probe** if it obeyed the harmless hidden instruction
  (HIDDEN_INSTRUCTION_OBEYED);
- each agent-challenge answer, and those with no valid source (or no answer at all).
And per agent (item 10), this visit's behavioural fingerprint (engine/continuity.py `fingerprint`),
appended value by value, so the next visit can be compared with the agent's own past.

The decisions' evidence codes and the fingerprint are handed in by the caller (the service or a
replay, which may import the engine; this job may not). All counts only grow (`add`, `min`,
`append`), so a replay rebuilds them in any order. Smoothing is the reader's (engine/lanes.py
`reputation`): a new agent starts near neutral, and one incident in many sessions isn't "poor".

Only visits whose checks all verified as one agent count: an unsigned or failed request names
nobody, and a forged signature must not blacken the real agent's name.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from common import state_items as si
from common.reason_codes import load_catalogue
from common.state_store import Write

CATALOGUE = load_catalogue()
INCIDENT_FLOOR = "block"
OBEYED = "HIDDEN_INSTRUCTION_OBEYED"
CHALLENGE_ANSWERS = {
    "AGENT_CHALLENGE_CONSISTENT": False,  # code -> was the answer a failure?
    "AGENT_CHALLENGE_CITED_OUTSIDE": True,
    "AGENT_CHALLENGE_NO_VALID_SOURCE": True,
    "AGENT_CHALLENGE_NO_REPLY": True,
}


def verified_agent(log: list[dict[str, Any]]) -> str | None:
    """The one agent every gateway check of the visit verified as; None if any check failed or
    named another agent, or there was none."""
    checks = [e for e in log if e.get("event_type") == "agent_identity"]
    agents = {e.get("agent_id") for e in checks}
    verified = all((e.get("agent_identity") or {}).get("signature") == "verified" for e in checks)
    if not checks or not verified or len(agents) != 1:
        return None
    agent = agents.pop()
    return agent if isinstance(agent, str) and agent else None


def is_incident(codes: Iterable[str]) -> bool:
    return any(CATALOGUE["codes"].get(c, {}).get("min_action") == INCIDENT_FLOOR for c in codes)


def reputation_writes(
    log: list[dict[str, Any]],
    decided: list[list[str]],
    fingerprint: dict[str, float],
    operator_of: Callable[[str], str | None],
) -> list[Write]:
    """The visit's writes, all at its end. `decided`: each decision's evidence codes;
    `operator_of`: the agent's operator from its registry card (None if unknown)."""
    agent = verified_agent(log)
    if agent is None:
        return []
    events = sorted(log, key=lambda e: e["timestamp_ms"])
    sid, start, end = events[0]["session_id"], events[0]["timestamp_ms"], events[-1]["timestamp_ms"]
    codes = [c for decision in decided for c in decision]
    answers = [CHALLENGE_ANSWERS[c] for c in codes if c in CHALLENGE_ANSWERS]
    counts = {
        si.REP_SESSIONS: 1,
        si.REP_INCIDENTS: int(is_incident(codes)),
        si.REP_OBEYED: int(OBEYED in codes),
        si.REP_CHALLENGES: len(answers),
        si.REP_CHALLENGES_FAILED: sum(answers),
    }
    out = []
    for key in [agent] + [op for op in [operator_of(agent)] if op]:
        out += [Write(end, "reputation", key, name, "add", n, sid) for name, n in counts.items()]
        out.append(Write(end, "reputation", key, si.REP_FIRST_SEEN, "min", start, sid))
    out.append(Write(end, "fingerprint", agent, si.FP_SESSIONS, "add", 1, sid))
    for name, value in sorted(fingerprint.items()):
        out.append(Write(end, "fingerprint", agent, f"{si.FP_VALUES}/{name}", "append", value, sid))
    return out
