# State store: in-memory, with a write journal (not Redis)

- **Date:** 2026-12-09
- **Design ref:** p.32 (builder choice: "in-memory state store or Redis"); p.19 ("small in-memory counters, read in constant time"); p.21 ("State-store and counter lookups (in memory) under 1 ms"; "No network calls anywhere in the scoring path"); p.5 (point-in-time reads)
- **Question:** where does the scorer's memory of the past live?

## Options considered

| | In-memory (Python dicts in one process) | Redis |
|---|---|---|
| Read speed | Microseconds; no I/O | A network round trip per lookup, even on localhost |
| Our rule "no network calls in the scoring path" (AGENTS.md invariant 1) | Kept | **Broken**: a Redis call goes over a socket |
| What the design says | p.19 and p.21 say "in memory" | Offered as an alternative |
| Setup for teammates | Nothing to install | One more server to install and run |
| Point-in-time replay and reproducibility | Simple: replay a time-ordered journal | Needs versioned keys or snapshots |
| Sharing between processes | Only one process can own it | Any process can read and write |

## Decision

**In-memory, owned by one process, the KYA service (`service/`).** Every write is also appended to a journal file (`data/state/journal.jsonl`), so a restart rebuilds memory by replaying it.

Other processes never touch the memory directly:
- the bank sends finished sessions to the service, and the service runs the after-session updaters;
- seed data (customer histories, the agent registry) is loaded from files at start-up.

## Why

1. **It keeps the scoring path free of network calls**, which is one of our core rules.
2. **It's what the design's latency plan assumes:** state lookups under 1 ms, and a p95 target of 30 ms.
3. **Our data is small:** a few hundred customers and thousands of sessions.
4. **Point-in-time correctness becomes a single check,** explained in `contracts/STATE_STORE.md`.

## Trade-off we accept

Only one process can own the store. With many scorer copies at production scale, a shared store such as Redis would be the next step. For the hackathon, one service process is enough, and it's the simpler thing to explain.
