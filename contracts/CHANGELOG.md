# Contracts changelog

Every change to `contracts/` gets an entry here, a version bump, and updated examples and tests in the same commit (see `contracts/AGENTS.md`).

## 1.19.0 (2026-12-13, live demo of every actor)

- **A visit that ends without a payment is scored once, at its end.** The bank asks `POST /score` before each payment; a visit that never pays (credential stuffing, scraping, a sign-up farm, a customer who only looked) was never decided live, although replays and the evaluation already decide it at its last event (`decision_point`). Now, when such a visit ends (logout, idle, shutdown, the orchestrator's finish), the bank sends its bounded log to `POST /score`, then `POST /observe`, so the view is as of the visit's last event, exactly as in a replay. The visit is over, so the bank acts on nothing: the decision goes to the audit log (and, in demo mode, the analyst console). Only visits that tried to bank are scored: a login attempt, a sign-up, or any event naming a customer; a stray visit (a tab opened after logout) is only observed. Record mode (no scorer) is unchanged (`bank/stepup` `end_visit`).
- The version moves in every schema; `examples/decision.example.json` names it.

## 1.18.0 (2026-12-12, the lead: option b after the Stage 3 recheck)

- **A sign-up's `cost_optimal` stops at `hold`.** Sign-ups aren't fused (3 legitimate ones recorded, none in validation), so p_fraud is 0.5, and at the ₹93,629 sign-up exposure the cost matrix chose block for every genuine new customer. The ceiling applies only to the cost-optimal candidate of `exposure_basis: signup_default` decisions (`common/decision_math.py` `SIGNUP_COST_CEILING`); rule floors, the novelty floor and the degraded floor are unchanged. `decision_problems()` checks the same rule.
- **Catalogue 1.3.0: `SESSION_FAMILIAR`** (actor, info), the counterpart of `NOVEL_SESSION` when the novelty score was measured and the session isn't novel. Before 3.3, "novelty unavailable" was the third reason of short visits with no payment; without it, 15 replayed agent visits had only 2 reasons and the engine refused them (a 503).
- The version moves in every schema; `examples/decision.example.json` names it.

## 1.17.0 (2026-12-12, PLAN step 2.12)

- **`details.degraded` may list `novelty`:** a component that is not built yet is reported as unavailable, like one that failed. Until the conformal novelty score exists (PLAN 3.3), every decision lists `novelty`, so the degraded floor (step-up) and the sentence "Scoring degraded: novelty unavailable" say what is true. Before, fusion's own "not built" entry covered it, and once fusion was trained the novelty floor's line ("this session is unlike anything seen in training") would have been claimed of every session without being measured.
- `details.novelty` stays 1.0 while the score is unavailable (unknown counts as novel); its description says so.
- The version moves in every schema; `examples/decision.example.json` names it.

## 1.16.0 (2026-12-12, PLAN step 2.11)

- **`reason_codes.toml` 1.2.0, two sentences reworded** (codes, lanes and floors unchanged):
  - `AGENT_KEY_MISMATCH`: "The request was not signed by the key the mandate names (a stolen mandate)". It now also covers a genuine mandate presented on an unsigned request, the same p.14 row: no key signed, so not the key the mandate names.
  - `AGENT_UNSIGNED`: "Not every request was signed by an agent, so no agent identity is verified". It is cited on every visit whose payment an unsigned request may have sent: a person's own (where "the agent did not sign" was untrue), and an agent visit with one unsigned request among signed ones.
- **Golden G06 has no `agent_identity` event:** the bank's gateway logs one only for a request that is signed or carries a mandate (1.9), and an agent in the customer's own browser does neither. Its "no mandate" floor now comes from the actor lane alone, as its `why` always said. The other ten goldens are byte-identical; the frozen baseline's answer on G06 is unchanged.
- `examples/decision.example.json` names the current versions (contract 1.16.0, catalogue 1.2.0).
- No schema rule changed; the version moves in every schema.

## 1.15.0 (2026-12-11, merging the first batch)

- **The bank seed's optional `new_customer_numbers_from`:** where the bank's sign-up numbering starts. Before, every bank numbered sign-ups from its own count of customers, so every sign-up run (whose bank starts with no customers) opened C0101, C0102…: 129 sign-up-farm sessions in 43 runs acted for four ids, which the state store would have read as four customers with long histories. The orchestrator now gives each run `100000 + 100 × run number` and each volunteer session a block of its own.
- **No session acts for two customers through a sign-up:** the bank sends a signed-in customer from `/signup` to their dashboard, as `/login` already did (one agent opened three accounts in one visit, which the event contract refuses). Bank behaviour only; no event rule changed.
- The version moves in every schema.

## 1.14.0 (2026-12-11, the 2.9 review)

- **Mandate counters (item 6) are written when a payment is decided,** not only when its visit ends: the service counts each payment it doesn't block, at the decision moment, and records it under the new field `counted/<session_id>`; the counter updater corrects the count to the payment's outcome when the visit ends, and applying a visit twice changes nothing. Before, an agent that never logged out, or dropped its visit cookie, was scored against empty counters every time.
- **A payment counts for its own customer:** the `principal_id` on its `transaction` event, not the last customer signed in during the visit (a sign-up or a second login in the same visit made the payment count for nobody). The profile updater (item 2) now gives each customer signed in during a visit their own session and payments.
- **Replays** apply each decision's counter writes right after it (`STATE_STORE.md`, "Replaying").
- No schema rule changed; the version moves in every schema.

## 1.13.0 (2026-12-11, PLAN step 2.9 and the 2.6 review)

- **Mandate counters (item 6) are keyed on the signed document,** never on `mandate_id` alone: SHA-256 of the signed bytes plus the signature (`mandate_key` in `common/state_items.py`). Fields `day/<date>` and `total/<period id>` (paise), on the payment's own India-time day and calendar period; they count executed and pending payments under a well-formed mandate issued to the visit's customer (`jobs/mandate_counters`).
- **The profile (item 2) counts only executed payments,** so a held payee isn't "paid before" next time.
- **The bank sends `scorer_input(...)`** (`common/scoring_input.py`, `EVENTS.md`): the events up to the payment's arrival number, bounded as the engine bounds them. Replays call the same function.
- **The store:** a late after-session write takes effect from the latest decided moment; the seed is let in at start-up (`KYA_STATE_AS_OF`); a torn last journal line is cut off; `/observe` refuses unreadable logs (400).
- No schema rule changed; the version moves in every schema.

## 1.12.0 (2026-12-11, PLAN step 2.6)

- **Arrival order** (`EVENTS.md`): event ids number a visit's events as they reach the bank (`e0001` …). What the scorer saw for a payment is the visit's events numbered up to its `transaction` event: `events_seen_by_scorer()` in `common/contracts.py`, for every replay. Already true of every log the bank wrote; no schema rule changed.
- **The service's bodies are frozen:** `POST /score` and `POST /observe` take `{"events": [...]}`; the answers (200, 400, 409, 413, 503) are listed in `STATE_STORE.md`.
- **The state store as built** (`STATE_STORE.md`): its calls, its write operations, each item's fields (`common/state_items.py`), the seed, the audit log, and where each of the contract's five tests lives.

## 1.11.0 (2026-12-11, PLAN step 2.1)

- **New: the mock bank's seed** (`bank_seed.schema.json`, `BANK_SEED.md`, `examples/bank_seed.example.json`). The run orchestrator writes one per run from the synthetic world, and the bank reads it; `simulation/` and `bank/` may not import each other, so the file is their interface. The bank hands its state back in the same format at a run's end, so the orchestrator can carry a customer's payments, payees and bills to their next run.
  - `clock_start_ms`: the bank's clock starts at this simulated moment and runs at normal speed (`null` = the real clock);
  - `paid_payees_by_customer`: everyone a customer has paid before, beyond the few transactions the dashboard lists, so `new_payee` stays right;
  - `directory`: the names the UPI and BBPS lookups answer with (the generic rail has none);
  - `transactions[].timestamp_ms`: optional.
  - Checked beyond the schema by `bank_seed_problems()`; `python kya.py validate --bank-seed <file>`.
- `bank/app/seed.json` (the demo seed) now follows it: `bank_seed_version`, `clock_start_ms: null`, and its directory, which used to be built into `bank/rails/rails.py`.

## 1.10.1 (2026-12-11, bug fixes before the first data runs, PLAN step 2.1)

- **`payment_outcome`: an allowed payment the rails refuse is `declined`.** The rule was "allow always executes", so when the rails refused an allowed payment (too little balance) the bank's honest `allow` + `declined` event failed the contract and was dropped, and the after-session updaters never learned the money didn't move. Allow now means `executed` or `declined`; block still never executes, and a step-up still ends in one or the other.
- **Every event must be strict JSON** (`event_problems` in `common/contracts.py`). Python's reader accepts NaN, infinite numbers and lone surrogates, and the schema can't see them; a log holding one can't be sent to the scorer, so one bad browser event could soften a block into a degraded step-up. No schema file changed for this, as in 1.9.2.
- **`read_log` splits `.jsonl` files on line feeds only.** `str.splitlines()` also split on U+2028 inside a JSON string (found by the 1.11 review).

## 1.10.0 (2026-12-09, PLAN step 1.7)

- **How an agent presents its mandate** (`MANDATE.md`): in the `KYA-Mandate` request header, as base64url of the mandate's UTF-8 JSON. The lead chose a header over a per-visit upload or a form field (`docs/decisions/mandate-header.md`). When the bank logs a payment, it copies the mandate into the `transaction` event's `agent_mandate` exactly as presented (`common/mandate_header.py`).
  - **A header the bank can't read** is logged as `{"unreadable_mandate": "<reason>"}`, so the authority lane blocks it as malformed instead of treating it as "no mandate". The `agent_mandate` field stays an open object, so no schema rule changed; its description names the header and the stand-in.
  - **Only strict JSON is read** (I-JSON, RFC 7493, which RFC 8785 builds on). A duplicate name, a number such as `1e400` or a lone surrogate is logged as `not_json`. Kept as it was, such a mandate would make a log the bank couldn't send to the scorer.
  - **At most 12,288 characters**, comfortably above a realistic worst case (about 6,800), and below 16 KiB, where the web server (uvicorn, through h11) may start refusing a request's headers. A longer header that reaches the bank is logged as `too_large`, and the issuer refuses to sign a mandate that wouldn't fit.
  - **The agent sends it only to the bank's own host:** it shows the customer's payees and limits.
- **Issuing mandates and device keys** (`MANDATE.md`): `python kya.py mandate issue | check`. Each of a customer's phones has its own synthetic key; device 1 is the key used since 1.8.0, so every signed example and golden is unchanged.
- **Goldens:** their mandates are now issued by `simulation/mandates/issue.py`. The committed files are byte-identical, which shows the issuer reproduces them exactly.

## 1.9.2 (2026-12-09, bug fix)

- **Goldens:** browser user agents now use the form real Chrome sends, `Chrome/131.0.0.0` (was `Chrome/131.0`). Chrome's reduced user agent always shows the major version followed by `.0.0.0`. A format no real browser sends would make the golden human look odd to the actor model for the wrong reason.
- **The validator** now gives schema patterns JSON Schema's meaning of `$` (end of text): Python's `re` also let a value with a trailing newline through every `^...$` pattern (`common/contracts.py`, `ContractValidator`). No schema file changed for this.

## 1.9.1 (2026-12-09, bug fix after PLAN step 1.1)

- **Payee ids: spaces inside a value are no longer removed everywhere.** They are removed only from account and consumer numbers, which people type in groups. Anywhere else (UPI ids, IFSC, biller and merchant ids) a space inside is refused, because joining `ramesh k@bank` into `rameshk@bank` could silently turn one payee into a different, valid one. Spaces around a value are still trimmed. Found by the bank's own test, which expects `bad id@okfake` to be refused.

## 1.9.0 (2026-12-09, PLAN step 1.1)

- **Payee-id spelling is fixed** (`EVENTS.md`, built by `common/identifiers.py`):
  - `upi` lower case;
  - `acct` = account digits, `@`, then the IFSC in **upper case**, checked against the RBI shape (4 letters, `0`, 6 letters or digits);
  - `bbps` = biller id in lower case, `/`, consumer number in upper case;
  - `merchant` lower case.
  The lead chose upper-case IFSC (`docs/decisions/payee-identifiers.md`). It matches how IFSC codes are printed and what the bank already writes.
- **Golden G05:** the scam account is now `acct:50100012345678@FAKE0000123`. It was lower case, unlike the IFSC the victim pasted.
- **New tests:** every payee id in the examples and goldens is already in its normalised spelling.

## 1.8.0 (2026-12-09, PLAN step 1.1)

- **Real Ed25519 signatures replace the placeholders** (`common/ed25519.py`, using the `cryptography` library).
  - `examples/mandate.example.json`, and its copy in `examples/all_event_types.json`, are now signed by customer C0042's synthetic device key. `principal_key_id` is that key's thumbprint. `common/tests/test_examples_agree.py` verifies the signature.
  - **Synthetic keys:** seed = SHA-256 of `KYA test key: <label>`, e.g. `principal C0042` or `agent A0008`. Agent A0007 keeps the RFC 8037 test key.
  - The mandate regression hash in `examples/canonical_vectors.json` changed, because `principal_key_id` is part of the signed bytes.
- **Goldens:** the mandates in G02, G03, G04 and G07 are signed by their customers' synthetic keys. Agents A0008, A0009, A0010 and A0666 have real synthetic keys instead of stand-in thumbprints. Each mandate's customer now lists its `device_key` in `store_facts`, so the state store can check the signature (PLAN 2.6). `tests/test_golden_sessions.py` verifies every golden mandate.
- `MANDATE.md` describes the signing functions and the synthetic keys.

## 1.7.0 (2026-12-09, PLAN step 0.12)

- **`label.schema.json`:** new required field `human_setup`, for the fairness slice. The design reports the false-positive rate separately for screen-reader, switch-access, voice-control and password-manager users (p.14, p.27), so each session must record which group it belongs to.
  - It has three parts: `device`, `assistive_tech` and `password_manager`.
  - It's required when any segment is human, and null otherwise (checked in `label_problems()`).
  - Answering is optional for volunteers: `null` inside means "chose not to say", kept apart from "none".
  - It lives only in the label, so the scorer can never use it as a feature.
- **Examples and goldens updated:** S-000002 (phone, no assistive technology); S-000004 (chose not to say); G01 (password manager, as its story says); G05.
- **`examples/decision.example.json`** now names the current versions (contract 1.7.0, catalogue 1.1.0).

## 1.6.0 (2026-12-09, PLAN step 0.9)

- **`golden/`:** 11 golden sessions, each with a log, a label and an expected answer. They cover both legitimate cases and every fraud typology, and they're built from the scripts in `simulation/golden/` (`python kya.py golden`). The index is `golden/README.md`.
- **`label.schema.json`:** new origin `golden` (reference fixtures; never part of any split).
- **`reason_codes.toml` 1.1.0:** new `ACCOUNT_PASS_THROUGH` (mule forwarding, p.19) and `SCRAPING_PATTERN` (p.24).
- **The example files use fictional companies:** the electricity biller is now `citypower` (was the name of a real electricity board) and the attacker's UPI handle is `billpay-help`. The mandate regression hash was updated to match.

## 1.5.0 (2026-12-09, PLAN step 0.8)

- **`reason_codes.toml`:** the reason-code catalogue (version 1.0.0). It has 93 evidence codes, each with a lane, a direction (risk / support / info / learned), a rule floor for authority and authenticity rules (exactly the design's p.14–16 tables), a design page and a sentence template. It also has 6 decision-line and 3 counterfactual templates. It's TOML, read by Python's standard `tomllib`, so no new library is needed.
- **`decision_problems()` now checks every sentence against the catalogue:**
  - each evidence item's lane, floor and direction ("a risk can never make a payment look safer");
  - its text is exactly the template filled with its params;
  - the decision line and counterfactual are catalogue sentences.
- **Money params** are pre-formatted with Indian digit grouping (`format_inr`: 1,50,000).
- **The example decision** now uses catalogue sentences.
- `python kya.py validate` prints UTF-8, so ₹ never crashes a Windows console.

## 1.4.0 (2026-12-09, PLAN step 0.7)

- **`STATE_STORE.md`:** the scorer's memory, with 12 items. For each: who writes it and when; the point-in-time rule (a view as of T is refused once a write at or after T exists); the replay order for training and evaluation; the interface for PLAN 2.6.
- **New extended event `payment_outcome`:** what the bank did after a decision (executed, declined or pending). It's consistent with the decided action, must follow its transaction in the same session, and is **never read by the scorer**.
- **For the bank team:** log `payment_outcome` after acting on a decision, and send finished sessions to `POST /observe` (`EVENTS.md`, steps 2 and 3). Earlier logs are still valid.

## 1.3.0 (2026-12-09, PLAN step 0.6)

- **`evidence.schema.json`:** one ledger item (code, lane, points, available, text, event ids, min_action). Unavailable means exactly 0 points.
- **`decision.schema.json`:** the scorer's output. It has the brief's five top-level fields, plus `details`: p_fraud, class probabilities, novelty, segments, exposure, expected costs, the four action candidates, hard_floor, decision line, counterfactual, reason ids, the ledger, points, lane scores, degraded components, agent challenge, input hash and versions.
- **`decision_problems()`:** checks that every decision obeys the design's rules (`DECISION.md`).
- **`common/decision_math.py`:** the brief's cost matrix, the cheapest action, strictest-of and the trust score. Shared by the engine, evaluation and validator.
- **`examples/decision.example.json`:** the injected-agent case, with numbers that agree.
- All schemas are now at 1.3.0. Nothing changed for the bank team.

## 1.2.0 (2026-12-09, PLAN steps 0.4 and 0.5)

- **`agent_card.schema.json`:** the registry entry for an agent, with Ed25519 public keys as JWKs. Each `kid` must be the key's RFC 7638 thumbprint, and private keys are rejected. Guide: `AGENT_CARD.md`.
- **`label.schema.json`:** the per-session answer key (design p.26), with segments for mixed sessions, `origin`, `seed` and `completed`. Fraud is judged by intent. Guide: `LABELS.md`.
- **`event.base.schema.json`:** `rail` is now a shared definition.
- **The examples now use the RFC 8037 test key** for agent A0007, so every example agrees on one fingerprint. The mandate's regression hash was updated to match.
- **New examples:** `agent_card.example.json` and `labels.example.json` (five labels).
- Nothing changed for the bank team: every earlier log is still valid.

## 1.1.0 (2026-12-09, PLAN step 0.3)

- **`mandate.schema.json`:** the full mandate format from design p.11, with limits in whole rupees.
- **The canonical form:** RFC 8785, with the `KYA-MANDATE-v1` label in front. Explained in `MANDATE.md`; test vectors in `examples/canonical_vectors.json`.
- **`event.base.schema.json`:**
  - `action`, `currency`, `merchant_category` and `key_thumbprint` are now shared definitions that the mandate reuses.
  - `agent_mandate` stays an open object **on purpose**: forged mandates must still produce valid logs, so the lanes can block them.
- **`examples/mandate.example.json`:** has a placeholder signature until PLAN 1.1. The example session now carries this full mandate.
- Nothing changed for the bank team: every 1.0.0 log is still valid.

## 1.0.0 (2026-12-09, PLAN step 0.2)

- **`event.base.schema.json`:** the brief's six event types and their fields, plus `event_id` and the transaction's `action`, `rail` and `payee_type`.
- **`event.extended.schema.json`:** eleven more event types and optional details objects (design p.10–11).
- **`agent_mandate`:** stays an open object until `mandate.schema.json` arrives in PLAN step 0.3.
- **`examples/all_event_types.json`:** one example of every event type.
- **`EVENTS.md`:** a guide to all of the above for people.
