"""Offline replays for the analyst console (PLAN 5.2: "offline replays of recorded sessions"), so
the demo still works if the venue's network or the LLM API fails.

`python kya.py demo replays` scores every golden session (contracts/golden/) on the state its
`store_facts` describe, and writes one file per golden in the console feed's format
(service/console_feed.py): the whole decision plus a trust line over the visit's prefixes.
The same prefix rule as the live feed is repeated here, because `evaluation/` may not import
`service/`; each prefix gets its own point-in-time view, built from the golden's facts.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from engine import decision_time, score
from engine.score import decision_point
from engine.tests.golden_store import golden_view

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "demo" / "replays"
MARKS = {
    "page_view",
    "click",
    "form_submit",
    "transaction",
    "content_view",
    "input_change",
    "agent_identity",
    "api_call",
    "probe_response",
}  # fmt: skip (the live feed's set)


def replay(folder: Path) -> dict[str, Any]:
    log = json.loads((folder / "log.json").read_text("utf-8"))
    expected = json.loads((folder / "expected.json").read_text("utf-8"))
    label = json.loads((folder / "label.json").read_text("utf-8"))
    facts = expected.get("store_facts", {})
    decision = score(log, golden_view(facts, log))
    scored = decision_point(log)
    start = scored[0]["timestamp_ms"]
    line = []
    for n in [i + 1 for i, e in enumerate(scored) if e.get("event_type") in MARKS]:
        prefix = scored[:n]
        try:
            d = score(prefix, golden_view(facts, prefix))
        except ValueError:  # too short to explain: a gap on the line
            continue
        last = prefix[-1]
        line.append(
            {
                "t_s": round((last["timestamp_ms"] - start) / 1000, 1),
                "event_id": last.get("event_id"),
                "event_type": last.get("event_type"),
                "page": last.get("page"),
                "score": d["agent_trust_score"],
                "action": d["action"],
                "top_reason": d["reason_codes"][0] if d["reason_codes"] else None,
            }
        )
    return {
        "session_id": log[0]["session_id"],
        "decided_at_ms": decision_time(log),
        "replay": folder.name,
        "title": expected["title"],
        "story": expected["story"],
        # a replay may show the truth beside the decision; live sessions never have it
        "truth": {k: label.get(k) for k in ("actor_class", "is_fraud", "typology")},
        "decision": decision,
        "trust_line": line,
    }


def write_replays(out: Path = OUT) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for folder in sorted((ROOT / "contracts" / "golden").glob("G*")):
        path = out / f"{folder.name}.json"
        path.write_text(
            json.dumps(replay(folder), indent=1, ensure_ascii=False) + "\n", "utf-8", newline="\n"
        )
        written.append(path)
    return written


if __name__ == "__main__":
    for p in write_replays():
        print(p.relative_to(ROOT))
