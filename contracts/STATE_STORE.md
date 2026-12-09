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
| 6 | Mandate counters | mandate_id | Payments per calendar day and amount per period (India time), counting payments whose `payment_outcome` is **executed or pending** | Counter updater after each session | authority (period and day limits) | p.16 |
| 7 | Payee history | payee_id | First seen; distinct payers and how fast that number grows; account opening time and last activity (dormant-then-active); money in, then straight out (pass-through speed) | Payee updater after each session; account data from the seed | context (mule signs) | p.18 |
| 8 | Cross-session sketches | payee, consumer number, fingerprint | HyperLogLog distinct payers per hour and per day; count-min payment counts; device and network fingerprints reused across sign-ups; MinHash index of near-identical sessions | Memory updater after each session | context | p.19 |
| 9 | Reputation | agent_id, operator_id | Sessions seen; incidents; times it obeyed the harmless hidden instruction; challenge-answer quality; first seen. Counts are smoothed, so a new agent starts near neutral. | Reputation updater after each session | authenticity | p.15 |
| 10 | Behavioural fingerprint | agent_id | A running summary of the agent's timing and navigation in its past sessions | Reputation updater after each session | authenticity (continuity) | p.15 |
| 11 | Mule watchlist | payee_id | Simulated watchlist entries, with their listing time | Seed | context | p.18 |
| 12 | Hot list | payee_id, consumer number | Payees confirmed as fraud | **Campaign-immunity study only** | context | p.19 |

**What counts as an "incident" (item 9):** a session where a deterministic rule fired, such as a bad signature or a mandate breach. Those are observed facts. "Confirmed fraud" from labels is used only in the campaign-immunity study.

**Why counters count executed *and pending* payments (item 6):** a spending limit should be judged against all money that has moved or may still move. Payments the bank declined or blocked don't count.

## Who writes and who reads

- **The KYA service (`service/`) owns the store.** It does three things:
  - loads the seed files from `data/state/` at start-up;
  - serves `POST /score`: the engine reads a view as of the decision time;
  - serves `POST /observe`: when a session ends, the bank sends the finished log, and the service runs the after-session updaters (`jobs/`). Each update is written to memory and appended to the journal.
- **The engine only reads.** A view can't write.
- **The journal** is `data/state/journal.jsonl`, one write per line: `effective_ms`, item, key, the change, and which session or seed file caused it. Replaying the journal rebuilds the store exactly.

## Replaying for training and evaluation

Training and evaluation rebuild the store exactly as a live bank would have seen it. They put three kinds of event on **one queue ordered by time**:
1. **seed writes**, at their own times;
2. **"decide"**: score a session at its decision time, using a view as of that time;
3. **"observe"**: apply a session's updates at the moment it ended.

Processing the queue in order means every decision sees exactly the past and nothing else, and the store's refusal rule would stop any mistake. Sessions can overlap in time: a session that ends while another is still running only affects decisions made after it ended.

## Interface (built in PLAN 2.6; the updaters in 2.9, 3.12–3.16)

| Call | What it does |
|---|---|
| `store.apply(write)` | Applies one write and appends it to the journal |
| `store.view(as_of_ms)` | Returns a read-only view. Raises if the store already holds a write at or after `as_of_ms`. |
| `view.<item>(key)` | Constant-time reads (for example `view.mandate_counters(mandate_id)`); reads never touch the disk |

**The tests the implementation must pass:**
- a write at T is invisible to a decision at T;
- a view as of T is refused once a write at T or later exists;
- the engine can't write through a view;
- replaying the journal gives the same store;
- `payment_outcome` events are never read by the scorer.
