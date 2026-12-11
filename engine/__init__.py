"""The scoring path: a pure library, score(log, view) -> decision (engine/AGENTS.md).

`view` is a read-only state-store view as of `decision_time(log)` (common/state_store.py)."""

from engine.score import decision_time, score

__all__ = ["decision_time", "score"]
