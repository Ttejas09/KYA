"""The state store: what the bank knew before a session, read as of a moment (design p.5).

The contract is contracts/STATE_STORE.md. How it works:

1. Every change is a `Write` stamped with `effective_ms`, the moment it became true: a device
   key added, a payee saved, a payment made, an agent card revoked.
2. Seed facts (the synthetic world, the agent registry) are *scheduled*. They wait in a queue
   ordered by time and enter the store only when time reaches them (`advance_to`). So a store
   seeded with the whole of November still knows nothing of 20 November on 10 November.
3. After-session updates (`POST /observe`) are *applied* at once, and appended to the journal
   (data/state/journal.jsonl), so a restart rebuilds the same store (`rebuild`). A write never
   reaches back before a view already handed out: one that arrives late (a visit finished only
   after later payments were decided) takes effect from the latest moment decided, when the
   store actually learned it. Otherwise a replay would show those decisions a fact the live
   scorer didn't have (invariant 9).
4. `view(T)` hands the engine a read-only window on the store as of T. It is **refused** if the
   store already holds any write at or after T: the store can't answer for a moment it has
   already moved past, so a decision never sees its own future (invariant 8).
5. A view goes stale as soon as anything new enters the store. Reading a stale view raises, rather
   than quietly showing a write that came after the view's moment.

Layout: item -> key -> record, where a record is a flat dict of fields. A field may carry a
sub-key after "/" (for example "paid/upi:asha@okfake" in a profile), so one record can hold a
whole map without nesting. The fields each item uses are listed in contracts/STATE_STORE.md.

Writes enter in time order, and writes at the same moment in the order they were scheduled or
applied; the journal keeps that order, so a replay rebuilds the store exactly. Within that,
`add`, `min`, `max` and `append` give the same result in any order (`add` takes whole numbers
only, since float sums change in their last digit with order; `append` keeps its list sorted).
`set`, and an `include` and `exclude` of the same value, depend on order.
"""

from __future__ import annotations

import bisect
import heapq
import json
import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from types import MappingProxyType
from typing import Any

# The twelve items of contracts/STATE_STORE.md, in its numbering.
ITEMS = (
    "principal_keys",  # 1: each customer's device public keys
    "profile",  # 2: usual payees, spend per category, hours, devices, agents
    "beneficiaries",  # 3: saved payees and registered billers
    "payee_directory",  # 4: known merchants and billers, their type and category
    "agent_registry",  # 5: agent cards, plus a key-id index
    "mandate_counters",  # 6: payments per day and amount per period
    "payee_history",  # 7: first seen, account opening, money in and out
    "memory",  # 8: cross-session sketches
    "reputation",  # 9: per agent and operator
    "fingerprint",  # 10: an agent's behavioural summary
    "mule_watchlist",  # 11: simulated watchlist entries
    "hot_list",  # 12: campaign-immunity study only
)
OPS = ("set", "add", "min", "max", "include", "exclude", "append")
SCALARS = (str, int, float, bool, type(None))


class FutureWriteError(RuntimeError):
    """The store already holds a write at or after the moment a view was asked for."""


class StaleViewError(RuntimeError):
    """Something entered the store after this view was taken."""


@dataclass(frozen=True, slots=True)
class Write:
    effective_ms: int  # when it became true
    item: str  # one of ITEMS
    key: str  # e.g. a principal id, payee id or agent id
    field: str  # e.g. "keys", "paid/upi:asha@okfake"
    op: str  # one of OPS
    value: Any  # JSON: a scalar, or for `set` any JSON value
    source: str  # the session id or seed file that caused it

    def __post_init__(self) -> None:
        # A bad write is a programming mistake in an updater: refuse it before it can change the
        # store, with a message naming what is wrong.
        if isinstance(self.effective_ms, bool) or not isinstance(self.effective_ms, int):
            raise ValueError(f"effective_ms must be whole milliseconds, not {self.effective_ms!r}")
        if self.item not in ITEMS:
            raise ValueError(f"unknown store item {self.item!r}")
        if self.op not in OPS:
            raise ValueError(f"unknown operation {self.op!r}")
        for name in ("key", "field", "source"):
            if not isinstance(getattr(self, name), str) or not getattr(self, name):
                raise ValueError(f"a write's {name} must be non-empty text")
        if self.op == "add" and (isinstance(self.value, bool) or not isinstance(self.value, int)):
            raise ValueError("`add` takes whole numbers (count paise, not rupees)")
        if self.op in ("min", "max", "append") and (
            isinstance(self.value, bool) or not isinstance(self.value, (int, float))
        ):
            raise ValueError(f"`{self.op}` takes a number")
        if self.op in ("include", "exclude") and not isinstance(self.value, SCALARS):
            raise ValueError(f"`{self.op}` takes a single text or number")
        # Strict JSON, so the journal can hold it. Scalars are checked directly: the world seed
        # makes half a million writes, and dumping each one would slow every start-up.
        if isinstance(self.value, float) and not math.isfinite(self.value):
            raise ValueError("a write's value must be finite")
        if not isinstance(self.value, SCALARS):
            json.dumps(self.value, allow_nan=False)

    def to_json(self) -> dict[str, Any]:
        return {
            "effective_ms": self.effective_ms,
            "item": self.item,
            "key": self.key,
            "field": self.field,
            "op": self.op,
            "value": self.value,
            "source": self.source,
        }

    @staticmethod
    def from_json(record: Mapping[str, Any]) -> Write:
        return Write(**{name: record[name] for name in Write.__dataclass_fields__})


def _frozen(value: Any) -> Any:
    """A read-only copy: what a view hands out can't be used to change the store."""
    if isinstance(value, dict):
        return MappingProxyType({k: _frozen(v) for k, v in value.items()})
    if isinstance(value, (set, frozenset)):
        return frozenset(value)
    if isinstance(value, list):
        return tuple(_frozen(v) for v in value)
    return value


class StateStore:
    def __init__(self, journal: Path | None = None) -> None:
        self._records: dict[str, dict[str, dict[str, Any]]] = {item: {} for item in ITEMS}
        self._key_owner: dict[str, str] = {}  # agent key thumbprint -> agent id (item 5)
        self._pending: list[tuple[int, int, Write]] = []  # (effective_ms, arrival, write) heap
        self._arrival = 0  # ties in time keep the order writes were scheduled in
        self._generation = 0  # bumps on every write in; a view remembers the one it saw
        self.latest_ms: int | None = None  # the newest write in the store
        self.served_ms: int | None = None  # the latest moment a view was handed out for
        self.journal = journal

    # --- writing ----------------------------------------------------------------------------
    def schedule(self, writes: Iterable[Write]) -> None:
        """Queue writes that become true later (seed facts). They enter at their own time."""
        for write in writes:
            heapq.heappush(self._pending, (write.effective_ms, self._arrival, write))
            self._arrival += 1

    def advance_to(self, ms: int) -> None:
        """Let in every scheduled write from before `ms`, oldest first."""
        while self._pending and self._pending[0][0] < ms:
            self._put(heapq.heappop(self._pending)[2])

    def apply(self, writes: Iterable[Write]) -> list[Write]:
        """Apply after-session writes now, and append them to the journal first; returns them as
        applied.

        A write from before a moment already decided takes effect from that moment instead (the
        store learned it then), so no decision already made would replay differently. Scheduled
        writes up to each write's moment go in before it, so the store still fills in time
        order. The journal is written before memory changes: if the disk refuses, the store is
        left as it was.
        """
        writes = [self._not_before_served(w) for w in writes]
        if self.journal is not None and writes:
            with open(self.journal, "a", encoding="utf-8", newline="\n") as journal:
                for write in writes:
                    journal.write(json.dumps(write.to_json(), sort_keys=True, allow_nan=False))
                    journal.write("\n")
        for write in writes:
            self.advance_to(write.effective_ms + 1)
            self._put(write)
        return writes

    def _not_before_served(self, w: Write) -> Write:
        if self.served_ms is None or w.effective_ms >= self.served_ms:
            return w
        return replace(w, effective_ms=self.served_ms)

    def _put(self, w: Write) -> None:
        record = self._records[w.item].setdefault(w.key, {})
        # Each operation in one line; all but `set` give the same result in any order.
        if w.op == "set":
            record[w.field] = w.value
        elif w.op == "add":
            record[w.field] = record.get(w.field, 0) + w.value
        elif w.op == "min":
            record[w.field] = min(record.get(w.field, w.value), w.value)
        elif w.op == "max":
            record[w.field] = max(record.get(w.field, w.value), w.value)
        elif w.op == "include":
            record.setdefault(w.field, set()).add(w.value)
        elif w.op == "exclude":
            record.setdefault(w.field, set()).discard(w.value)
        elif w.op == "append":
            bisect.insort(record.setdefault(w.field, []), w.value)
        # Item 5 is also read by key id (a request's keyid): keep that index beside the cards.
        if w.item == "agent_registry" and w.field == "card" and w.op == "set":
            for key in w.value["keys"]:
                self._key_owner[key["kid"]] = w.key
        if self.latest_ms is None or w.effective_ms > self.latest_ms:
            self.latest_ms = w.effective_ms
        self._generation += 1

    def written(self, item: str, key: str, field: str, default: Any = None) -> Any:
        """What the store holds now in one field, whatever its moment: only for the service's
        own updaters, to know what they already wrote (has this payment been counted?). Never
        handed to the engine, which reads only through a view as of its moment."""
        found = self._records[item].get(key)
        return default if found is None or field not in found else _frozen(found[field])

    # --- reading ----------------------------------------------------------------------------
    def view(self, as_of_ms: int) -> StateView:
        """A read-only view as of `as_of_ms`: exactly the writes from before that moment.

        Lets in the scheduled writes from before the moment first, then refuses if the store
        already holds a write at or after it (contracts/STATE_STORE.md, the one rule).
        """
        if isinstance(as_of_ms, bool) or not isinstance(as_of_ms, int):
            raise ValueError(f"a moment is whole milliseconds, not {as_of_ms!r}")
        self.advance_to(as_of_ms)
        if self.latest_ms is not None and self.latest_ms >= as_of_ms:
            raise FutureWriteError(
                f"the store already holds a write at {self.latest_ms}, "
                f"not before {as_of_ms}: it can't answer for an earlier moment"
            )
        if self.served_ms is None or as_of_ms > self.served_ms:
            self.served_ms = as_of_ms
        return StateView(self, as_of_ms)

    def snapshot(self) -> dict[str, Any]:
        """Everything in the store as plain sorted JSON, to compare two stores exactly."""
        out: dict[str, Any] = {}
        for item, records in self._records.items():
            out[item] = {
                key: {f: sorted(v) if isinstance(v, set) else v for f, v in sorted(r.items())}
                for key, r in sorted(records.items())
            }
        return out


class StateView:
    """What the engine gets: reads only, as of one moment, and only while nothing new arrived."""

    __slots__ = ("_store", "_generation", "as_of_ms")

    def __init__(self, store: StateStore, as_of_ms: int) -> None:
        self._store = store
        self._generation = store._generation
        self.as_of_ms = as_of_ms

    def _records(self, item: str) -> dict[str, dict[str, Any]]:
        if self._store._generation != self._generation:
            raise StaleViewError("the store changed after this view was taken; take a new view")
        return self._store._records[item]

    def record(self, item: str, key: str) -> Mapping[str, Any] | None:
        """One record, read-only; None if the store knows nothing under this key."""
        found = self._records(item).get(key) if isinstance(key, str) else None
        return None if found is None else _frozen(found)

    def field(self, item: str, key: str, field: str, default: Any = None) -> Any:
        found = self._records(item).get(key) if isinstance(key, str) else None
        return default if found is None or field not in found else _frozen(found[field])

    def submap(self, item: str, key: str, prefix: str) -> dict[str, Any]:
        """The fields named "<prefix>/<sub-key>", as {sub-key: value}."""
        found = self._records(item).get(key) if isinstance(key, str) else None
        start = prefix + "/"
        return {
            f[len(start) :]: _frozen(v) for f, v in (found or {}).items() if f.startswith(start)
        }

    def agent_card(self, agent_id: str) -> Mapping[str, Any] | None:
        return self.field("agent_registry", agent_id, "card")

    def agent_card_for_key(self, key_id: str) -> Mapping[str, Any] | None:
        owner = self._store._key_owner.get(key_id) if isinstance(key_id, str) else None
        return None if owner is None else self.agent_card(owner)


# --- the journal ------------------------------------------------------------------------------
def read_journal(path: Path) -> list[Write]:
    """Every write in a journal file, in the order it was applied.

    A last line with no line feed is a write the process was stopped in the middle of. It never
    reached memory (the journal is written first), so it is cut off the file and ignored; the
    next append then starts on a line of its own. A broken line anywhere else is an error.
    """
    path = Path(path)
    if not path.exists():
        return []
    with open(path, "rb") as journal:
        data = journal.read()
    whole = data[: data.rfind(b"\n") + 1]
    if len(whole) < len(data):
        with open(path, "r+b") as journal:
            journal.truncate(len(whole))
    lines = whole.decode("utf-8").split("\n")
    return [Write.from_json(json.loads(line)) for line in lines if line]


def replay_store(seed: Iterable[Write], journal: Path) -> StateStore:
    """A store to replay any past decision from: the seed and the journal queued, nothing let in
    yet. Its view as of T holds exactly the writes from before T, which is what the live store
    held when it decided T (it refuses a view once it holds anything from T on, and a late write
    is stamped no earlier than the last moment decided). Nothing is journalled again."""
    store = StateStore()
    store.schedule(seed)
    store.schedule(read_journal(journal))
    return store


def rebuild(seed: Iterable[Write], journal: Path | None, as_of_ms: int | None = None) -> StateStore:
    """The store after a restart: the seed, plus every journalled write, in time order.

    The journalled writes are already on disk, so they are scheduled (not re-journalled), then
    let in up to the newest of them: the store is back where it stopped, and a decision older
    than any observed session is refused, as before the restart. `as_of_ms` lets the seed in up
    to the earliest moment the store will be asked about, so the first decision doesn't pay for
    loading half a million writes (design p.21: nothing loads per request).
    """
    store = StateStore(journal=journal)
    store.schedule(seed)
    past = read_journal(journal) if journal is not None else []
    store.schedule(past)
    if past:
        store.advance_to(max(w.effective_ms for w in past) + 1)
    if as_of_ms is not None:
        store.advance_to(as_of_ms)
    return store
