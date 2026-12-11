# The engine's runtime: the store as built, arrival order, lane budgets, long logs

- **Date:** 2026-12-11.
- **Decided by:** the lead, who accepted the four recommendations below ("ok build all of them one by one").
- **Design refs:** p.5 (point-in-time state), p.19 (in-memory counters), p.21–22 (latency budget, bounded input, fail safe, audit and replay).
- **Code:** `common/state_store.py`, `common/state_items.py`, `jobs/state_seed/`, `jobs/profile_update/`, `engine/runtime.py`, `engine/score.py`, `service/app.py`. Contract 1.12.0 (`contracts/STATE_STORE.md`, `contracts/EVENTS.md` "Arrival order"). Commits `9140e1a`, `2dea9da`, `393c456`, `33b23ac`, `9d91a40`, `547dbe5`.
- **Builds on:** `decisions/state-store.md` (in memory, one owner, a journal; not Redis).

## 1. What a replay must see: arrival order

**Question (from the 1.11 review):** the bank numbers events as they arrive (`e0001`, `e0002`, …) but writes the log sorted by timestamp. A telemetry batch that arrives after a payment was scored can sort *before* it. A replay that cuts the log at the `transaction` would then see events the live decision never saw.

| Option | Cost |
|---|---|
| Store the exact body the bank sent to `POST /score` | A second copy of every visit; the bank changes |
| **Use the arrival numbers already in the log** | Nothing new is logged; one helper |

**Decision:** the event id's number is the arrival order. `events_seen_by_scorer(log, transaction_event_id)` in `common/contracts.py` keeps the events numbered up to the transaction's own. Replays, training and evaluation use it. Contract 1.12.0 records it.

**Measured:** in the 85 visits recorded so far, 81 events arrived after an earlier-sorted payment and would have leaked into a naive replay.

## 2. Lane time budgets

**Decision:** each lane has **10 ms** (`LANE_BUDGET_MS`). A lane that errors or overruns is degraded:
- its evidence becomes unavailable with 0 points, so a slow lane can't move the score;
- **any item carrying a rule floor (`min_action`) is kept**, so a slow authority lane still blocks (invariant 2: only tighten);
- the degraded floor makes the action at least step-up (invariant 4);
- the audit record lists each overrun, and a replay applies the same overruns, so a decision degraded by a slow laptop replays to the same output (invariant 9).

**Why 10 ms:** the design's budget (p.21) is 30 ms p95 for the whole decision across five lanes; with the store, the four rule lanes together take under 2 ms.

## 3. Long logs

**Decision:**
- pointer samples are capped at **1,000** per log, thinned evenly, with each kept sample's `dt_ms` carrying the gap it now covers;
- a log over **3,000** events is scored on its last 3,000, **plus every server-written event** (payments, identities, page views, outside content, challenges), so no payment, signature or flagged page drops out of the window; the ledger then cites `LOG_WINDOWED`;
- the fast `log_problem` check (types known, ids and times present, the session's own id) runs on the scoring path. Full schema validation (`jsonschema`) stays at write time: it costs about **168 ms** on a 408-event log, over the whole budget.

## 4. Where seeding and updaters live

**Decision:** in `jobs/`. `jobs/state_seed/` turns the world, the registry and the runs' edits into timed writes; `jobs/profile_update/` turns an observed visit into writes. Training and evaluation import the same `jobs/` code, so a replay rebuilds memory exactly as the live service does (AGENTS.md §5).

## The store as built

- **Every write has a time.** Seed writes are queued and enter as the store moves forward; after-session writes (`POST /observe`) enter at the visit's end and are journalled first.
- **A view is as of a moment.** `view(T)` lets in queued writes before T, then is refused if the store holds any write at or after T. A view goes stale the moment a later write enters.
- **Order doesn't matter** for every operation but `set` (add, min, max, include, exclude, append), so replaying the journal in time order rebuilds the same store.
- **The seed:** 557,074 writes from the world, the registry and the runs' edits, built in about 1.4 s at start-up. Rebuilt through the store, every customer's profile equals `profile_of` in `simulation/principals/history.py`, for all 300 customers.
- **The agent registry** is two writes per revoked card (registration, revocation), so the store never holds a future revocation.
- **A revoked phone key** no longer verifies mandates it signed before the revocation (the 1.7 recommendation; `STATE_STORE.md`). The lead can say otherwise.

## Measured

On the lead's laptop (i7-13620H), 71 recorded visits scored through the store: **p50 0.88 ms, p95 1.72 ms**, in process.

## Known limits (prototype depth)

- **Device ids:** the world's history records a device *number*, the bank logs a hashed id. Until a customer's first observed visit, the store has no hashed ids for them, so device evidence is unavailable (never "new"). After `/observe`, it is known.
- **A late `/observe`:** if a visit's observation arrives after a later decision was already made, a replay of that later decision sees the observation and may differ. The audit record says which writes the live decision saw; a replay that must match should replay the journal only up to it.
- **Not seeded yet:** the volunteers' own edits (`data/labels/humans/sessions.jsonl`) and the money recruited mules received (`mule_received`), both cross-session memory (PLAN 3.15).
- **An added payee isn't logged as succeeded** by the bank (only the request), so item 3 grows only from the seed, not from live visits.
- **Balances** aren't in the store; the exposure for a login-only session uses the documented fallback.
- **The goldens** still put `client.automation_flag` on server-written events, which the real bank never does. Regenerating them would re-pin the frozen baseline's golden answers, so it waits for a reason to change them.
