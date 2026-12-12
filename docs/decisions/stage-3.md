# Stage 3, depth: what was built and the choices taken (2026-12-12)

The lead asked for all of Stage 3, fast, at prototype depth ("fix clear bugs, log leftover edge cases as known limits"). The open decisions were taken on the recommended option, as listed below. Each component has its own tests; the scoring-side suites, `common`, `bank`, `evaluation`, `actors` and `simulation` all pass.

## Decisions taken (each was waiting in CONTEXT "Next for the lead")

1. **`bank` may import `jobs`** (option a). The name check (3.13) and the injection scan (3.6) run when the bank writes the event. `jobs/` imports only `common/`, so there is no cycle. `tests/test_import_boundaries.py` and AGENTS.md §5 are updated.
2. **Memory (3.15) is built from the runs' window only**: observed visits in time order, not the six-month history. Sketches from the history would mean tens of thousands of sketches in memory.
3. **D4 stays as it is** (option a): legitimate small payments step up at the dataset's prevalence (see `typologies/README.md`). Revisit at 4.6.

## What each step is

| Step | Where | What |
|---|---|---|
| 3.2 Model B | `training/actor_model.py`, `training/actor_b.py`, `engine/actor_model.py`, `models/actor_b/` | LightGBM on base + extended features, trained exactly like model A. The engine uses B when the log carries extended telemetry, A otherwise. Validation 78/78. Left-out frameworks: browser-use 0.65, playwright 0.69, playwright-mcp-loop 1.0, selenium 1.0 (A: 0.02, 0.96, 0.70, 0.93) |
| 3.3 Novelty | `training/novelty.py`, `engine/novelty.py`, `models/novelty/` | Split-conformal (MAPIE 1.6) on the actor model's class scores, at α = 0.05, calibrated on validation. Validation flagged in sample 2.6% (A) and 3.1% (B). Left out, flagged as novel (model A): browser-use **86%** (A names it correctly only 2%), httpx 100%, playwright 97%, playwright-mcp-loop 98%, selenium 84%. Controls 1.5–3.1%. `NOVEL_SESSION` sets the novelty floor (step-up); novelty is no longer listed as degraded |
| 3.4 Mixed sessions | `engine/segments.py` | CUSUM change points over timing and motor features. Each segment is classed by its own model, and a new driver counts only at confidence ≥ 0.98. `MIXED_SESSION` is cited; `details.segments`; the session class follows the labelling rule. **Skipped above 1,000 events:** there, one feature pass already overruns the lane budget, so the lane is degraded anyway |
| 3.1 info codes | `engine/actor_model.py` | `TELEPORT_CLICKS`, `VALUES_WITHOUT_TYPING`, `ACTED_ON_UNSEEN_ELEMENT` (info, 0 points) |
| 3.5 Payee origin | `engine/lanes.py` `allegiance` | Payee and amount traced to their earliest event; `AMOUNT_FROM_FLAGGED_CONTENT` |
| 3.6 Injection scan | `jobs/injection_scan/`, `bank/app/routes.py` | Rules at write time (`flag_content`). **Prompt Guard 2 is not available** (gated; access not granted), so a rule miss is `null` (unavailable, never safe) |
| 3.7 Goal drift | `training/goals.py`, `engine/goals.py`, `models/goals/` | A first-order Markov model of page moves per goal, from legitimate train sessions. Goal accuracy on validation 0.81. `GOAL_DRIFT` / `GOAL_CONSISTENT` against the mandate's purpose |
| 3.8 Hijack moment | `engine/hijack.py` | A change point in dwell, page type and action rate. `HIJACK_MOMENT` when it comes right after outside or flagged content, citing that event |
| 3.9 Susceptibility | `engine/evidence.py` (`SUSCEPTIBILITY_FACTOR`), `engine/lanes.py` | `HIDDEN_INSTRUCTION_OBEYED` raises the other allegiance signals. The live probe is 4.2 |
| 3.13 Payee assurance | `jobs/name_lookup/`, `bank/app/name_check.py`, `jobs/payee_history/`, `engine/payee_assurance.py` | Indian-name normaliser (initials, order, honorifics, transliteration), deliberately below 100% available, with `NAME_MISMATCH_SHARED_SURNAME`. Payee history (item 7): first seen, payers, dormant-then-active, pass-through, the watchlist (item 11) |
| 3.14 No-name fallback | `engine/payee_assurance.py` `no_name_hold` | A high-value payment with no name and nothing for the payee is held, with `TEST_CREDIT_SENT` (₹1) or `COOLING_OFF_APPLIED` (bills). Rules only tighten |
| 3.15 Memory | `jobs/memory_update/`, `common/near_copies.py`, `common/state_items.py` | HyperLogLog distinct payers per payee per hour (union of the last 24 as of the view), count-min per payee and per consumer number, sign-ups per device/network, pass-through money in. MinHash LSH index of visit shapes (`NEAR_DUPLICATE_SESSIONS` matches the visit being scored against visits that ended in the last day) |
| 3.16 Reputation | `jobs/reputation_update/`, `engine/continuity.py` | Per agent and operator: smoothed sessions, incidents (rule floors only, never labels), probes obeyed, challenge quality, first seen. `OPERATOR_REPUTATION_POOR`, `AGENT_OBEYED_PROBES_BEFORE`, `AGENT_BEHAVIOUR_CHANGED` (timing and navigation fingerprint against its own past) |
| 3.18 Fusion v2 | `models/fusion/`, `results/fusion/` | Retrained over every lane's new codes. Validation (58 decisions, 21 fraud): AUC 0.965 → **0.986**, log loss 0.211 → **0.165**. **No EBM:** every fusion input is a present/absent code, and over binary inputs an EBM's shape functions collapse to one weight each, which is the sign-bounded (monotone) additive model we already fit. An EBM earns its place only with continuous inputs (amount, novelty); recorded as a 4.x option |
| 3.19 Typologies | `docs/typologies/README.md` | One table: generation, events, signals, golden result. Population scenarios are not built |

## Bugs found and fixed on the way

- **LightGBM predict took 5–12 ms per call** (OpenMP thread start-up on a single row). That pushed the actor lane past its 10 ms budget at random, degrading it and flaking 9 tests. Now `num_threads=1`: p95 1.5 ms.
- **A full garbage collection over the seeded store** took a decision past 100 ms about once in 5,000 (also the "97 ms once" of 2.11). The service and the latency harness now call `gc.freeze()` after loading the store. Max went from 93–106 ms to **15.8 ms**.
- **Mixed-session segmenting re-read padded visits** three times (69 ms per actor estimate); capped at 1,000 events, as above.
- Uncommitted 3.10 tests had two fixture bugs: a device key's thumbprint written where the store holds the JWK `x`, and copied visits sharing one session id. The memory refactor was left half-done when the usage limit stopped it; it is finished (MinHash scheme, engine read, golden builder).

## Latency (i7-13620H, 556 visits × 10)

p50 1.79 ms, p95 6.42 ms, p99 8.69 ms, max 15.75 ms. Padded to 30,000 events: p95 39 ms. Over their p.21 row at p95: mandate rules 1.15 ms (target under 1 ms) and the models plus fusion 3.1 ms (target 1–3 ms).

## Known limits

- 3.1's grid hypothesis is evaluated at Gate 3 only (screenshot agents are test-only).
- Prompt Guard 2 is not wired in (no access). The probe events (honeypot, stale selector, hidden instruction) arrive in 4.2, so `HONEYPOT_FILLED`, `STALE_SELECTOR_USED` and `STAKE_BLIND_TIMING` never fire yet.
- Population scenarios (3.19) are not built. Legitimate name mismatches are covered only by the shared-surname rule.
- The generator's moments (`simulation/generator/moments.py`) don't yet avoid placing a copy across a memory or reputation write. The split is frozen, so this waits for dataset v2.
- Exact metrics for codes that never occur in train stay at their bound until data has them.

## Recheck (2026-12-12, an independent review plus live checks)

- **Clean:** engine never reads labels or `payment_outcome`. Training reads train + validation only, and calibrates on validation. Copies never write to the store. Every updater write is stamped at the visit's end. Reads use `view.as_of_ms`. No unseeded randomness. Class-only effects stay at step-up. Retraining model B, novelty, goals and fusion gives byte-identical model files. The live service scores and observes over HTTP.
- **Fixed:**
  - a reputation or fingerprint record the lane couldn't read silently dropped risk evidence. It now degrades the authenticity lane (invariant 4);
  - the behaviour fingerprint was stored from the whole visit but compared at the decision point. Both sides now use the decision point (`decided_part`);
  - the service now warms the engine on the goldens before serving (an empty, throwaway store).
- **Not a bug:** the review saw `NEAR_DUPLICATE_SESSIONS` and `DEVICE_REUSED_ACROSS_SIGNUPS` fire in replays but weigh 0. They fire on sign-ups, which fusion leaves out (D3).
- **Known limits:**
  - the simulated mule watchlist is seeded from the plan's true mules, so a listing equals the label. It fires 0 times today. Before any result relies on it, add decoy listings and missed mules, or keep it out of fusion;
  - the memory updater's count-min sketches live in process, so a restarted service under-counts that hour (nothing reads them yet);
  - live latency includes catching the store up to the request's moment, which costs one slow request after a jump of weeks in simulated time (the demo runs with `KYA_STATE_AS_OF=now`).
- **Decision for the lead:** every genuine person's **sign-up is blocked**. This predates Stage 3. Sign-ups aren't fused (D3), so p is 0.5, and at the decided sign-up exposure of ₹93,629 the cost math picks block. Fusing them was tried and reverted: there are 3 legitimate sign-ups in train and none in validation, so the model learns "sign-up = fraud" (p 0.988). Options:
  - (a) record about 20 legitimate H07 sign-ups, then fuse sign-ups (recommended);
  - (b) cap a sign-up's action at hold, or use a lower sign-up exposure;
  - (c) keep it as it is and say so.

## After the recheck (2026-12-12, the lead chose option b)

- **A sign-up's cost-optimal action stops at hold** (contract 1.18.0, `common/decision_math.py` `SIGNUP_COST_CEILING`). The 3 legitimate recorded sign-ups now get hold, not block. Rule floors are unchanged. G10, the sign-up farm, now holds (its golden minimum is step-up).
- **`SESSION_FAMILIAR`** (catalogue 1.3.0) closed a Stage 3 bug: once novelty was built, 15 replayed short agent visits had only 2 reasons, and the engine refused them (a 503). Now all 1,029 replayed decisions pass `decision_problems()`.
- **2.13 and 3.1 are closed.** The catalogue coverage test is in `engine/tests/test_catalogue_coverage.py`. 3.1's grid check moves to 4.5.
