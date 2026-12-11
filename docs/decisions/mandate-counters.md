# The mandate's period and daily counters, and its compiled rules

- **Date:** 2026-12-11.
- **Decided by:** the lead accepted the plan for 2.9 ("ok build all of them one by one"): counters in the store, keyed on the signed document and never on `mandate_id` alone, counting executed and pending payments in India-time calendar periods. The details below are the builder's, within that plan; the one change from PLAN's wording is in §3.
- **Design refs:** p.15–16 (authority lane: "period and day counters"; each rule with a minimum action), p.19 (small in-memory counters).
- **Code:** `common/state_items.py` (item 6), `jobs/mandate_counters/`, `engine/lanes.py` (`counter_limits`), `engine/mandate_rules.py`. Contract 1.13.0. Commits `a5bbb12`, `68e9356`, `d41e2cf`.

## 1. What a counter is keyed on

**The hash of the signed document plus its signature** (`mandate_key`): SHA-256 of the bytes the customer's key signed (`KYA-MANDATE-v1\n` + canonical JSON), then a line feed and the signature.

- **Why not `mandate_id`:** anyone can copy a genuine mandate's id into a forgery (the 1.7 review). Keyed on the id, a forgery's payments would fill the genuine mandate's limits, and the genuine mandate's check could read the forgery's.
- **Why the signature too:** a copy that keeps every field but changes one character of the signature is a different document, so it gets counters of its own.
- **A document that can't even be put in signed form** (a date written as `9e15`) has no key and no counters. No key could have signed it, and the authority lane already blocks it.

## 2. What is counted, and when

- **Executed and pending** payments (`STATE_STORE.md`): a limit covers money that has moved or may still move. Declined and blocked payments spent nothing.
- **Fields:** `day/<YYYY-MM-DD>` (one more payment) and `total/<period id>` (the amount in paise, so sums are exact in any order). Both use the payment's own India-time day and calendar period: `day:2026-11-02`, `week:<its Monday>`, `month:2026-11`.
- **When:** the writes take effect when the visit ended, like every after-session update. A payment never counts towards its own decision.
- **The visit being decided:** its earlier payments aren't in the store yet, and the scorer never reads their outcomes. So each earlier payment under the same mandate counts **as if it went through**. That is the stricter reading, and a retried duplicate is exactly what the daily count is for.
- **The check:** this payment is number (store count + earlier in the visit + 1) today, and brings the period to (store total + earlier in the period + this amount). Over the limit, the lane cites `MANDATE_DAILY_COUNT_EXCEEDED` or `MANDATE_PERIOD_LIMIT_EXCEEDED`, each with a hold floor. `MANDATE_WITHIN_SCOPE` is now claimed when no rule fired, counters included.

## 3. Which mandates are counted

**A well-formed mandate issued to the visit's own customer.** PLAN 2.9 (from the 1.7 review) said "count only payments under mandates that verified". The point of that line was to stop a forgery filling a genuine mandate's counters. The key in §1 already guarantees it: only the byte-for-byte genuine document, signature included, ever writes to the genuine counters.

- **Not verified in the updater:** checking the signature there would need the customer's device keys as of the payment, but the store has already moved past that moment.
- **Payments under a byte-for-byte copy of a genuine mandate** (a stolen mandate replayed in the customer's own account) do count. Money moved under that mandate, so its limit is the right place to count it.
- **The lead can still ask for verification.** It would mean recording the scorer's verdict in the log, or keeping key history in the store.

## 4. Compiled rules

`compiled(mandate)` (`engine/mandate_rules.py`) builds a `CompiledMandate` once: allowed payees normalised, actions and categories as sets. It is cached under the same `mandate_key`, never the id, so a forgery seen first can't leave its rules behind for the genuine mandate. Each rule is a plain function of the compiled mandate and the payment, paired with its catalogue code in `RULES`; the code's `min_action` is the floor. The cache is bounded (4,096 mandates; it empties when full). Plain Python, not Cedar (kept by the lead).

## 5. Proof

`engine/tests/test_authority_proof.py` generates signed mandates with every period kind and daily limit, plants the store's earlier counts, and breaks one rule at a time. Every breach, the two counters included, cites its code and gets at least its floor, over 400 cases per run. A test ties the proof to every authority floor in the catalogue. Across visits: `tests/test_mandate_counters_end_to_end.py` (a second payment the same day holds, a declined one doesn't count, the month adds up).

## Known limits

- **Concurrent visits:** two visits open at the same time under one mandate don't see each other's payments until each ends, so together they can pass a limit that each alone keeps. One visit's own earlier payments are always counted.
- **Hostile forms of a payment amount** (non-finite numbers) are refused by the bank before they're logged. A crafted log holding one crashes the counters, and the authority lane then fails closed to `MANDATE_MALFORMED` (block).
