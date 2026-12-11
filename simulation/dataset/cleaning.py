"""Which recorded sessions the dataset keeps, and what it notes about the kept ones (PLAN 2.15).

The lead fixed these rules on 2026-12-11 (docs/decisions/dataset-v1.md) from what was known
about the recording itself, before any model existed, so no result can have shaped them.

Dropped (the session stays in data/, with `split: null` and its reason in the manifest):
- emptied_account: the 7 runs recorded on a ₹0 balance under the first balance fix
  (decisions/orchestrator.md §5). The customer had nothing to pay with, so the bank refused
  every payment, which a real customer's bank wouldn't.
- adapter_bug_died: a page-code agent whose replies browser-use kept rejecting (the nested-reply
  bug, fixed at 17:42 on 2026-12-11) and that never finished. Its label can't be trusted: an
  attack it died in looks like an attack it resisted.

Kept, with a flag, so later steps can compare results with and without them:
- adapter_bug_completed: hit by the same bug but finished its task. Each rejected reply cost one
  more model call, so its pauses run longer than a healthy agent's.

Failed screenshot runs are kept: the design keeps failed runs (PLAN 2.4), and their labels
already say `completed: false`.
"""

from __future__ import annotations

from simulation.dataset.sources import DatasetSession

EMPTIED_ACCOUNT_RUNS = frozenset(
    {"R-00389", "R-00406", "R-00143", "R-00200", "R-00216", "R-00336", "R-00420"}
)


def exclusion_reason(session: DatasetSession) -> str | None:
    """Why the session is left out of every split, or None if it is kept."""
    if session.run_id in EMPTIED_ACCOUNT_RUNS:
        return "emptied_account"
    if session.nested_reply_rejected and not session.label["completed"]:
        return "adapter_bug_died"
    return None


def session_flags(session: DatasetSession) -> list[str]:
    """What the manifest notes about a kept session that its label doesn't already say."""
    if session.nested_reply_rejected and session.label["completed"]:
        return ["adapter_bug_completed"]
    return []
