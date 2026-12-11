"""A made-up merged batch for the dataset builder's tests (PLAN 2.15). Never the real data/.

`FakeBatch` writes the same files `kya.py merge` and `kya.py human` leave in data/: logs,
labels, runs.jsonl, the volunteers' sessions.jsonl and each agent run's actor.out. Every log
and label is a copy of a golden session (contracts/golden/) with a new session id, so they pass
both contracts as the real ones do.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = {
    "human": ROOT / "contracts/golden/G01_human_bill_payment",
    "agent": ROOT / "contracts/golden/G02_legit_agent_in_mandate",
    "bot": ROOT / "contracts/golden/G09_mule_forwarding",
}


def golden(kind: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    folder = GOLDEN[kind]
    events = json.loads((folder / "log.json").read_text(encoding="utf-8"))
    label = json.loads((folder / "label.json").read_text(encoding="utf-8"))
    return events, label


class FakeBatch:
    """Add runs and volunteer visits, then `write()` the batch under `root/data`."""

    def __init__(self, root: Path) -> None:
        self.data = root / "data"
        self.runs: list[dict[str, Any]] = []
        self.visits: list[dict[str, Any]] = []
        self.count = 0

    def session(self, kind: str, **label_changes: Any) -> str:
        """One session copied from a golden one, with its label changed as asked."""
        self.count += 1
        session_id = f"S-fake{self.count:04d}"
        events, label = golden(kind)
        events = [dict(event, session_id=session_id) for event in events]
        label = copy.deepcopy(label) | {"session_id": session_id, "origin": "real_run"}
        label |= label_changes
        # Keep the segment saying the same as the label, as the orchestrator writes them.
        for field in ("framework", "model"):
            if field in label_changes:
                label["segments"][0][field] = label_changes[field]
        log = self.data / "raw" / f"{session_id}.jsonl"
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(
            "".join(json.dumps(e) + "\n" for e in events), encoding="utf-8", newline="\n"
        )
        path = self.data / "labels" / f"{session_id}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(label, indent=1) + "\n", encoding="utf-8", newline="\n")
        return session_id

    def run(
        self,
        run_id: str,
        kind: str = "agent",
        window: str = "train",
        scenario_id: str = "agent.legit.bill_payment.mandate",
        sessions: int = 1,
        actor_out: str | None = "",
        laptop: str = "lead",
        **label_changes: Any,
    ) -> list[str]:
        """A run of the plan, its sessions, and (unless actor_out is None) its actor.out."""
        ids = [self.session(kind, **label_changes) for _ in range(sessions)]
        verdict = label_changes.get("is_fraud", golden(kind)[1]["is_fraud"])
        self.runs.append(
            {
                "run_id": run_id,
                "scenario_id": scenario_id,
                "window": window,
                "at_ms": 1_793_600_000_000 + len(self.runs),
                "sessions": [{"session_id": i, "is_fraud": verdict} for i in ids],
            }
        )
        if actor_out is not None:
            folder = self.data / "runs" / laptop / "runs" / run_id
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "actor.out").write_text(actor_out, encoding="utf-8")
        return ids

    def volunteer(self, person_id: str, customer_id: str, sessions: int = 1) -> list[str]:
        """One volunteer visit on their kept customer."""
        ids = [self.session("human", person_id=person_id) for _ in range(sessions)]
        self.visits.append({"person_id": person_id, "customer_id": customer_id, "session_ids": ids})
        return ids

    def write(self) -> Path:
        runs = "".join(json.dumps(r) + "\n" for r in self.runs)
        (self.data / "runs.jsonl").write_text(runs, encoding="utf-8", newline="\n")
        humans = self.data / "labels" / "humans"
        humans.mkdir(parents=True, exist_ok=True)
        visits = "".join(json.dumps(v) + "\n" for v in self.visits)
        (humans / "sessions.jsonl").write_text(visits, encoding="utf-8", newline="\n")
        return self.data
