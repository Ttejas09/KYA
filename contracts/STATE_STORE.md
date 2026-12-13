# The state store: the scorer's memory of the past

The scorer reads **one session's log** plus a **read-only state store**: what the bank already knew before this session (design p.5). This page says what the store holds, who writes each part and when, and the rule that keeps the future out.

*Where it lives and why it's in-memory, not Redis: [docs/decisions/state-store.md](../docs/decisions/state-store.md).*

## The one rule: the scorer never sees the future

- **Every change to the store is a write, and every write has an `effective_ms`:** the moment it became true. For an after-session update, that's when the session ended. For seed data, it's the record's own time, e.g. when a beneficiary was added.
- **The scorer gets a read-only view "as of T"**, where T is the timestamp of the event being decided (the session's last transaction, or its last event if it has none). That's exactly what a live bank would know at that moment.
- **The store refuses a view as of T if it already holds any write with `effective_ms ≥ T`.** It can't answer a question about a moment it has already moved past. Leakage is therefore impossible by construction, rather than avoided by being careful.
- **A session's own updates are written only after it ends**, so a session never sees itself.
- **Labels never enter the store.** Updates come only from what was observed in the logs. The single exception is the campaign-immunity scenario study, which is kept apart from the headline results (design p.19, p.28).

## What comes through the log, not the store

These already arrive as events, with their own timestamps, so they're point-in-time automatically:
- injection flags (`content_view.injection_flag`);
- name-lookup results, bill amounts due;
- signature checks;
- probes, agent challenges and replies.

The store holds only what needs **history across sessions**.

## What the store holds

| # | Item | Key | What's in it | Written by, when | Read by | Design |
|---|---|---|---|---|---|---|
| 1 | Principal keys | principal_id | The customer's device public keys (JWKs), with added and revoked times | Seed (`simulation/principals`) | authority (mandate signature) | p.11 |
| 2 | Principal profile | principal_id | Usual payees; spend per category (median and spread); median transfer; usual days and hours; known devices; session rhythm; agents used | Seed, then the profile updater after each session | context, exposure | p.18 |
| 3 | Saved beneficiaries and registered billers | principal_id | Payee ids, each with its added time | Seed, then the updater when an add-payee succeeds | allegiance (payee origin) | p.16 |
| 4 | Payee directory | payee_id | Known merchants and billers, with their category and type | Seed | context (purpose fit) | p.18 |
| 5 | Agent registry | agent_id, plus a key-id index | Agent cards (`agent_card.schema.json`) | Seed (`simulation/registry`), then registration and revocation | authenticity | p.14 |
| 6 | Mandate counters | the signed mandate's key (1.13.0): SHA-256 of its signed bytes plus its signature, **never `mandate_id` alone** | Payments per calendar day and amount per period (India time), counting payments whose `payment_outcome` is **executed or pending**, under a well-formed mandate issued to the payment's own customer (1.14.0: the `principal_id` on its `transaction` event) | **The service, the moment a payment is decided** (allow, step-up or hold; 1.14.0), then the counter updater when its visit ends, which corrects the count to the payment's outcome | authority (period and day limits) | p.16 |
| 7 | Payee history | payee_id | First seen; distinct payers and how fast that number grows; account opening time and last activity (dormant-then-active); money in, then straight out (pass-through speed) | Payee updater after each session; account data from the seed | context (mule signs) | p.18 |
| 8 | Cross-session sketches | payee, consumer number, fingerprint | HyperLogLog distinct payers per hour and per day; count-min payment counts; device and network fingerprints reused across sign-ups; MinHash index of near-identical sessions | Memory updater after each session | context | p.19 |
| 9 | Reputation | agent_id, operator_id | Sessions seen; incidents; times it obeyed the harmless hidden instruction; challenge-answer quality; first seen. Counts are smoothed, so a new agent starts near neutral. | Reputation updater after each session | authenticity | p.15 |
| 10 | Behavioural fingerprint | agent_id | A running summary of the agent's timing and navigation in its past sessions | Reputation updater after each session | authenticity (continuity) | p.15 |
| 11 | Mule watchlist | payee_id | Simulated watchlist entries, with their listing time | Seed | context | p.18 |
| 12 | Hot list | payee_id, consumer number | Payees confirmed as fraud | **Campaign-immunity study only** | context | p.19 |

**What counts as an "incident" (item 9):** a session where a deterministic rule fired, such as a bad signature or a mandate breach. Those are observed facts. "Confirmed fraud" from labels is used only in the campaign-immunity study.

**Why counters count executed *and pending* payments (item 6):** a spending limit should be judged against all money that has moved or may still move. Payments the bank declined or blocked don't count. The profile (item 2) counts only executed payments: a held payment hasn't happened, and a payee KYA held once must not be "paid before" the next time.

**Why counters are keyed on the signed document (item 6):** anyone can copy a genuine mandate's id into a forgery. Keyed on the id, a forgery's payments could fill the genuine mandate's limits, or the genuine one's be read under the forgery's rules. Keyed on the hash of what the customer's key signed plus the signature, a copy that changes one field or one character has counters of its own, which no genuine mandate ever reads.

**Why counters are written when a payment is decided (1.14.0):** a visit is observed only when it ends (logout, 30 minutes idle on the same visit cookie, shutdown), and the visit cookie is the client's to keep or drop. Counted only at `/observe`, an agent that never logged out, or sent each payment on a fresh visit, was scored against empty counters every time, so the daily count and the period limit never applied. So the service counts each payment it doesn't block, at the decision moment (a decision never counts towards itself: its view excludes that moment), and records the payment's event id under `counted/<session_id>`. When the visit ends, the counter updater compares each payment's outcome with that record: one that didn't move (declined, or a step-up never confirmed) is taken back off, one never counted (the scorer was unreachable) is added. Applying a visit twice changes nothing. The authority lane adds an earlier payment of the same visit only if the store doesn't hold it yet, as if it went through.

## Who writes and who reads

- **The KYA service (`service/`) owns the store.** It does three things:
  - loads the seed files from `data/state/` at start-up;
  - serves `POST /score`: the engine reads a view as of the decision time; then the service counts the payment on its mandate (item 6), unless it was blocked;
  - serves `POST /observe`: when a session ends, the bank sends the finished log, and the service runs the after-session updaters (`jobs/`). Each update is written to memory and appended to the journal.
  - a session that ends **without a payment** is first sent to `POST /score` (decided at its last event, as in a replay), then to `POST /observe` (1.19.0). The bank acts on nothing: the visit is over.
- **The engine only reads.** A view can't write.
- **The journal** is `data/state/journal.jsonl`, one write per line: `effective_ms`, item, key, the change, and which session or seed file caused it. Replaying the journal rebuilds the store exactly.

## Replaying for training and evaluation

Training and evaluation rebuild the store exactly as a live bank would have seen it. They put three kinds of event on **one queue ordered by time**:
1. **seed writes**, at their own times;
2. **"decide"**: score a session at its decision time, using a view as of that time, then apply the decision's own counter writes (item 6, `decided_writes` in `jobs/mandate_counters`), as the live service does;
3. **"observe"**: apply a session's updates at the moment it ended.

Processing the queue in order means every decision sees exactly the past and nothing else, and the store's refusal rule would stop any mistake. Sessions can overlap in time: a session that ends while another is still running only affects decisions made after it ended.

## Interface (built in PLAN 2.6: `common/state_store.py`; the updaters in 2.9, 3.12–3.16)

| Call | What it does |
|---|---|
| `store.schedule(writes)` | Queues seed writes. Each enters the store only when time reaches it, so a store seeded with all of November knows nothing of 20 November on 10 November |
| `store.advance_to(T)` | Lets in every queued write from before T, oldest first |
| `store.apply(writes)` | Applies after-session writes now; appends them to the journal first |
| `store.view(T)` | Lets in the queued writes from before T, then returns a read-only view. Raises if the store already holds a write at or after T |
| `view.record(item, key)`, `view.field(...)`, `view.submap(...)`, `view.agent_card(...)`, `view.agent_card_for_key(...)` | Constant-time reads of read-only copies; never touch the disk. A view raises once anything newer enters the store |
| `rebuild(seed, journal)` | The store after a restart: the seed queued, the journal replayed up to its newest write |

**Writes:** `effective_ms`, item, key, field, operation, value and source. The operations are `set`, `add` (whole numbers only), `min`, `max`, `include`, `exclude` and `append` (kept sorted). All but `set` give the same result in any order, which is what lets a replay rebuild the store exactly.

**Layout:** a record is a flat set of fields; a field may carry a sub-key after `/`. The field names are fixed in `common/state_items.py`, which both the writers (`jobs/`) and the engine's reads use:

| # | Item | Fields (2.6) |
|---|---|---|
| 1 | `principal_keys` | `keys`: the `x` of each device key, included at `added_at`, excluded at `revoked_at`. A revoked phone's key no longer verifies any mandate, even one it signed before |
| 2 | `profile` | `since_ms`; `sessions`; `payments`; `paid/<payee>`; `amounts/<category or transfer>`; `transfers`; `hour/<0-23>`; `weekday/<0-6>`; `devices` (history device numbers); `device_hashes` (observed visits); `agent_sessions/<agent>`, `agent_first/<agent>`, `agent_last/<agent>`. Read back as `profile_of`'s shape (tested on all 300 customers) |
| 3 | `beneficiaries` | `saved`, `billers` |
| 4 | `payee_directory` | `payee_type`, `category` |
| 5 | `agent_registry` | `card`: set at `registered_at` (as it read then), again at `revoked_at`. Indexed by key id too |
| 6 | `mandate_counters` | `day/<YYYY-MM-DD>`: payments that India-time day; `total/<period id>`: paise in that period (`day:2026-11-02`, `week:<its Monday>`, `month:2026-11`); `counted/<session_id>`: the event ids of that visit's payments now counted (1.14.0). The day and period are the payment's own. Written at the decision moment, and corrected (`add` a negative, `exclude`) when its visit ended |
| 7 | `payee_history` | `account_opened_ms` |
| 8 | `memory` | keys `payee:<id>`, `device:<hash>`, `principal:<id>`; counts named by the reads (3.15 fills them) |
| 9 | `reputation` | `sessions`, `incidents` (3.16 fills them) |

**Seeding** (`jobs/state_seed`): the world files, the registry and, once merged, the runs' edits (`run_world.json`, `runs.jsonl`), every record as a write at its own time.

## The service's answers (1.12.0)

`POST /score` and `POST /observe` take `{"events": [...]}` (`EVENTS.md`).

| Answer | Meaning |
|---|---|
| 200 + decision | Scored, with a view as of the decision moment (`engine.decision_time`: the last payment, or the last event) |
| 400 | The body or the log can't be read (no list of events, a time that isn't whole milliseconds, an unknown event type) |
| 409 | The store has already moved past this moment, so a view as of it would hold its future |
| 413 | Body over 2 MiB |
| 503 | Scoring failed; never a decision |
| `/observe` 200 `{"observed": true, "writes": n}` | The profile updater's writes, journalled, then applied |

Any answer but a decision means the bank applies step-up. Each decision also gets a line in the audit log (`data/state/audit.jsonl`): the input's hash, the versions, each lane's time and any lane over its budget, and the answer, so `engine.score.replay_problems` can replay it.

**The store only moves forward.** Scoring a later moment, then an earlier one, gives 409 for the earlier one. In a demo, restart the service before going back in time.

**A write never reaches back before a decision (1.13.0).** An after-session write from before the latest moment already decided (a visit finished only after later payments were scored) takes effect from that moment instead, when the store learned it, and is journalled so. A replay of those decisions then sees what the live scorer saw. After a restart, that moment comes from the audit log.

**Start-up (1.13.0).** The service lets the seed in up to the earliest moment it will be asked about: the runs' first day, or `KYA_STATE_AS_OF` (an ISO date or time in India time, whole ms, or `now`), so no request pays for loading it. A torn last journal line (the process stopped mid-write; it never reached memory) is cut off at start-up. `/observe` answers 400 to a log the scorer couldn't read either, including any time outside 1970–2100.

**The tests the implementation must pass:**
- a write at T is invisible to a decision at T (`common/tests/test_state_store.py`);
- a view as of T is refused once a write at T or later exists (same file);
- the engine can't write through a view (same file, and `engine/tests/test_state_view.py` checks the engine's source);
- replaying the journal gives the same store (`common/tests/test_state_store.py`, `service/tests/test_service.py`);
- `payment_outcome` events are never read by the scorer (`engine/tests/test_state_view.py`).
