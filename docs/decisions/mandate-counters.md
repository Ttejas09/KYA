# The mandate's period and daily counters, and its compiled rules

- **Date:** 2026-12-11.
- **Decided by:** the lead accepted the plan for 2.9 ("ok build all of them one by one"): counters in the store, keyed on the signed document and never on `mandate_id` alone, counting executed and pending payments in India-time calendar periods. The details below are the builder's, within that plan; the one change from PLAN's wording is in §3.
- **Design refs:** p.15–16 (authority lane: "period and day counters"; each rule with a minimum action), p.19 (small in-memory counters).
- **Code:** `common/state_items.py` (item 6), `jobs/mandate_counters/`, `engine/lanes.py` (`counter_limits`), `engine/mandate_rules.py`, `service/app.py` (counting at `/score`). Contracts 1.13.0 and 1.14.0 (§6). Commits `a5bbb12`, `68e9356`, `d41e2cf`, `fb5a636`.

## 1. What a counter is keyed on

**The hash of the signed document plus its signature** (`mandate_key`): SHA-256 of the bytes the customer's key signed (`KYA-MANDATE-v1\n` + canonical JSON), then a line feed and the signature.

- **Why not `mandate_id`:** anyone can copy a genuine mandate's id into a forgery (the 1.7 review). Keyed on the id, a forgery's payments would fill the genuine mandate's limits, and the genuine mandate's check could read the forgery's.
- **Why the signature too:** a copy that keeps every field but changes one character of the signature is a different document, so it gets counters of its own.
- **A document that can't even be put in signed form** (a date written as `9e15`) has no key and no counters. No key could have signed it, and the authority lane already blocks it.

## 2. What is counted, and when

- **Executed and pending** payments (`STATE_STORE.md`): a limit covers money that has moved or may still move. Declined and blocked payments spent nothing.
- **Fields:** `day/<YYYY-MM-DD>` (one more payment) and `total/<period id>` (the amount in paise, so sums are exact in any order). Both use the payment's own India-time day and calendar period: `day:2026-11-02`, `week:<its Monday>`, `month:2026-11`.
- **When (changed in 1.14.0, §6):** at the decision moment, for every payment the scorer didn't block; then corrected to the payment's outcome when its visit ends. A payment never counts towards its own decision: its view excludes its own moment.
- **The visit being decided:** an earlier payment of the same visit is usually already in the store (counted when it was decided; `counted/<session_id>` lists it). One that isn't (blocked, or the scorer was unreachable) counts **as if it went through**, since the scorer never reads outcomes. That is the stricter reading, and a retried duplicate is exactly what the daily count is for.
- **The check:** this payment is number (store count + earlier in the visit + 1) today, and brings the period to (store total + earlier in the period + this amount). Over the limit, the lane cites `MANDATE_DAILY_COUNT_EXCEEDED` or `MANDATE_PERIOD_LIMIT_EXCEEDED`, each with a hold floor. `MANDATE_WITHIN_SCOPE` is now claimed when no rule fired, counters included.

## 3. Which mandates are counted

**A well-formed mandate issued to the payment's own customer** (the `principal_id` on its `transaction` event; 1.14.0, §6). PLAN 2.9 (from the 1.7 review) said "count only payments under mandates that verified". The point of that line was to stop a forgery filling a genuine mandate's counters. The key in §1 already guarantees it: only the byte-for-byte genuine document, signature included, ever writes to the genuine counters.

- **Not verified in the updater:** checking the signature there would need the customer's device keys as of the payment, but the store has already moved past that moment.
- **Payments under a byte-for-byte copy of a genuine mandate** (a stolen mandate replayed in the customer's own account) do count. Money moved under that mandate, so its limit is the right place to count it.
- **The lead can still ask for verification.** It would mean recording the scorer's verdict in the log, or keeping key history in the store.

## 4. Compiled rules

`compiled(mandate)` (`engine/mandate_rules.py`) builds a `CompiledMandate` once: allowed payees normalised, actions and categories as sets. It is cached under the same `mandate_key`, never the id, so a forgery seen first can't leave its rules behind for the genuine mandate. Each rule is a plain function of the compiled mandate and the payment, paired with its catalogue code in `RULES`; the code's `min_action` is the floor. The cache is bounded (4,096 mandates; it empties when full). Plain Python, not Cedar (kept by the lead).

## 5. Proof

`engine/tests/test_authority_proof.py` generates signed mandates with every period kind and daily limit, plants the store's earlier counts, and breaks one rule at a time. Every breach, the two counters included, cites its code and gets at least its floor, over 400 cases per run. A test ties the proof to every authority floor in the catalogue. Across visits: `tests/test_mandate_counters_end_to_end.py` (a second payment the same day holds, a declined one doesn't count, the month adds up).

## 6. The 2.9 review (independent subagent, 2026-12-11)

Given the code, not our conclusions. Three bugs confirmed with the reviewer's own scripts, all fixed with tests that fail on the old code (contract 1.14.0):

1. **A visit that ended under another customer counted nothing.** The updater took "the visit's customer" from the last `principal_id`, so a payment under C0101's mandate followed by a sign-up (which logs the new account in without ending the visit) or a second login was skipped; repeated, that slipped past both limits. Now each payment counts for the customer on its own `transaction` event. The profile updater had the same flaw (C0101's payment landed in C0104's profile); `visits_of_bank_log` now gives each customer signed in their own session and payments.
2. **Counted only at `/observe`, a visit never observed never counted.** A visit is observed at logout, after 30 minutes idle on the same visit cookie, or at shutdown, and the cookie is the client's to keep or drop. A script that dropped it, or an agent that never logged out, was scored against empty counters every time, and `MANDATE_WITHIN_SCOPE` was claimed. Now the service counts each payment it doesn't block **at the decision moment** (journalled like every write), and `/observe` corrects it: a payment that didn't move is taken back off, one never counted is added, and observing a visit twice changes nothing (the `counted/<session_id>` record). Replays apply the same writes right after each decision (`STATE_STORE.md`); `replay_store()` rebuilds the store for any past moment.
3. **`/observe` answered 500 to an amount that overflows** (`1e307`), losing the visit. It now answers 400. Only a crafted log can carry one; the bank refuses such a payment before it executes.

Checked and fine by the reviewer: India-time days and periods (UTC 18:30, Monday weeks, month ends, the leap day), exact paise, no second spelling of a genuine signature, forgeries unable to read or fill genuine counters, huge amounts still blocking.

## Known limits

- **Two payments decided in the same millisecond** under one mandate: the second view is refused (409), and the bank fails safe to step-up. Otherwise each decision sees every earlier one.
- **A step-up never confirmed in a visit never observed** stays counted until the visit is observed: the counters err strict, never lenient.
- **`/observe` has no authentication:** the service listens on the bank's loopback only. Anyone able to post to it could change a mandate's counts either way: fill them (false holds), or claim a payment was declined and take it back off. A real deployment would authenticate the bank's calls.
- **Hostile forms of a payment amount** (non-finite numbers) are refused by the bank before they're logged. A crafted log holding one crashes the counters, and the authority lane then fails closed to `MANDATE_MALFORMED` (block).
