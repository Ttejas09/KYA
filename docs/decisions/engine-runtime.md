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

**The first decision after start-up** pays for letting in the seed writes between the start moment and its own. The service lets the seed in at start-up up to the runs' first day (1 Nov), or to `KYA_STATE_AS_OF` (a date, whole ms, or `now`). Measured on G04 moved to each date: 95 ms on 15 Nov, 139 ms on 15 Dec, 231 ms on 30 Dec from the default; 7–21 ms when started an hour before. **For a demo on the real clock, start the service with `KYA_STATE_AS_OF=now`.** (Before the fix, the first decision loaded everything: about 800 ms, over the bank's 0.5 s timeout.)

## What the independent review found (8 confirmed, all fixed with tests that fail on the old code)

1. **A padded visit softened a block.** Contract-valid mouse batches grew G04's body past 2 MiB; the service answered 413 and the bank's client turned that into step-up. The bank now sends `common.scoring_input.scorer_input`: the events numbered up to the payment, bounded by the same rules the engine applies (pointer cap, last window plus every server event). That also closes the race where a telemetry batch landing between the payment's event and the read was sent live but not replayed.
2. **The first decision loaded the whole seed** (about 800 ms): the start-up advance above.
3. **A late `/observe` reached back** before decisions already made (a visit abandoned without logging out is finished only later), so replays differed from live. Such writes now take effect from the latest moment decided, when the store learned them; after a restart that moment comes from the audit log.
4. **The authenticity lane lost its block** when its reputation read raised: rule findings are now complete before the store is read, and a record without both counts gives no reputation claim (an unknown incident count is not zero).
5. **Observed visits never recorded their agent:** `agent_id` sits on the event, not inside the signature check.
6. **No transfer history meant nothing at risk** for an add-payee visit: it now falls back to the login cap.
7. **`/observe` took any time**, and one far-future event moved the store past every real moment; a torn last journal line stopped every restart. `/observe` now runs the readability check (times must fall in 1970–2100), and a torn last line is cut off at start-up.
8. **Crafted logs crashed:** a mandate that isn't an object is now unreadable (block); a log of only payment outcomes is a 400.

Also from the review, fixed: memory counts can't overwrite profile facts; a held (pending) payment no longer makes its payee "paid before" (the mandate counters still count pending); audit lines are written before the answer leaves; the store's docstring no longer claims `include`/`exclude` are order-independent.

**Left as known limits:** the visit's end comes from its last event, which may be a browser event up to 5 s ahead of the server, so another visit's payment in those seconds gets 409 (step-up); a sign-up's account is known from its run's start, minutes before the sign-up itself; a visit flooded with thousands of server-written events (one page request each) can still exceed the body limit and fall back to step-up.

## Known limits (prototype depth)

- **Device ids:** the world's history records a device *number*, the bank logs a hashed id. Until a customer's first observed visit, the store has no hashed ids for them, so device evidence is unavailable (never "new"). After `/observe`, it is known.
- **Not seeded yet:** the volunteers' own edits (`data/labels/humans/sessions.jsonl`) and the money recruited mules received (`mule_received`), both cross-session memory (PLAN 3.15).
- **An added payee isn't logged as succeeded** by the bank (only the request), so item 3 grows only from the seed, not from live visits.
- **Balances** aren't in the store; the exposure for a login-only session uses the documented fallback.
- **The goldens** still put `client.automation_flag` on server-written events, which the real bank never does. Regenerating them would re-pin the frozen baseline's golden answers, so it waits for a reason to change them.
