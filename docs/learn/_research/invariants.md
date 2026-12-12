# invariants: the 12 rules and the tests that enforce them

Facts only, no prose. Every number and claim carries its source. "not computed" where none exists.

Researcher: R0-A, 2026-12-12, HEAD `b1a2f6e`. Every test name and line below was found with `git grep -n "def test_..." -- '*.py' ':!actors/attacks/cards' ':!data'` at HEAD in this session and re-confirmed for the main ones. A test is listed only if it checks the invariant directly; where none exists the row says "no enforcing test found".

- **Status:** the rules are in force from Stage 0 (AGENTS.md §6, lines 119–132, heading "## 6. Invariants: never break these (tests enforce them)"). Some halves wait for unbuilt parts (probes 4.2, fusion 2.12, the test run 4.5).
- **Built by:** the lead (the rules and nearly all tests); `bank/tests/test_logging.py` comes from Teammate 1's bank (1.2–1.6) with the lead's fixes.
- **Pulled forward:** n/a.
- **Design pages:** p.2 (principles: "Machine learning can only tighten", "Missing evidence is never evidence of safety", "Fail safe", "No LLM in the decision path"), p.12 ("Being an agent is never a penalty by itself"), p.13–14 (probes, fairness), p.19–21 (ledger, reasons, audit), p.21–22 (latency, fail-safe), p.26 (splits), p.30 (risks: identity fields).
- **Brief pages:** p.5 ("Latency: p95 under 100 ms", "Explainability", "Privacy: ... synthetic or public data"), p.6 ("Share of decisions with reason codes (target 100%)"), p.7 ("Honest evaluation: report all results on a held-out test set never used for training or tuning").

## 1. Sources read
- `AGENTS.md` lines 119–132 — the 12 invariants (one per line: invariant n is on line 120 + n).
- `tests/AGENTS.md` — the planned cross-area tests (three listed files do not exist; §16).
- Test files named below, at HEAD; `engine/score.py` lines 35, 225, 232.
- `docs/learn/_research/_BRIEF.md` §2 (the lead's hard rules).

## 2. Commits (oldest first; from `git log` and `git show --stat`)
| commit | subject | main files |
|---|---|---|
| `3c10114` | Add plan, agent rules and per-area briefs | `AGENTS.md` (first statement of the invariants) |
| `9e1600a` | Step 0.1: repo skeleton, task runner and import-boundary test | `tests/test_import_boundaries.py` (invariant 1) |
| `0956769` | Step 0.6: evidence and decision formats, shared decision maths | `common/tests/test_decision_contract.py`, `common/tests/test_decision_math.py` (invariants 2–5) |
| `c181a35` | Step 0.8: reason-code catalogue, enforced on every decision | `common/tests/test_reason_codes.py` (invariants 5, 12) |
| `94734b1` | Step 2.10: the authority proof | `engine/tests/test_authority_proof.py` (invariant 2) |
| `9140e1a`–`cccc5d7`, `abf2490` | Step 2.6: the state store ... runtime safety | `common/tests/test_state_store.py`, `engine/tests/test_runtime.py`, `service/tests/` (invariants 4, 8, 9, 11) |
| `85f9a34`, `483f547` | Step 2.7: the actor lane's base features | `engine/tests/test_actor_features.py` (invariants 3, 7) |
| `0564db3` | Step 2.8: actor model A | `engine/tests/test_actor_model.py`, `training/tests/test_training.py` (invariants 4, 6, 7, 11) |
| `9901e55`, `b64b0f5` | Step 2.11 (a), (b) | `engine/tests/test_authenticity.py` (invariants 2, 4, 8, 12) |

(Commit-to-file mapping for 2.6–2.11 is from CONTEXT §8 and file history; individual line ranges not traced per commit.)

## 3. Files and functions
| file | its job | key functions / classes (name, line) |
|---|---|---|
| `tests/test_import_boundaries.py` | static import rules | `BANNED_IN_ENGINE` 40, `test_engine_never_imports_network_or_llm_code` 86 |
| `common/tests/test_decision_contract.py` | the decision auditor `decision_problems()` must catch every broken rule | tests at 175–335 (below) |
| `engine/tests/test_authority_proof.py` | property-based proof of the authority floors | `test_every_breach_gets_at_least_its_rules_floor` 177 |
| `engine/tests/test_runtime.py` | lane budget, degraded, replay | 61, 77, 90, 110, 117, 125 |
| `common/tests/test_state_store.py` | point-in-time store | 31, 43, 51, 60, 199 |
| `engine/tests/test_actor_features.py`, `engine/tests/test_actor_model.py` | identity-blind features and model | 57, 75, 81; 39, 63, 93, 110 |

## 4. Libraries and tools
| library | what it is | why chosen / what was rejected (source) | licence (source) | pyproject extra | import line as written (path:line) | the 1–2 functions we use |
|---|---|---|---|---|---|---|
| pytest | test runner | AGENTS.md §8 | MIT (`docs/decisions/licences.md` 74) | `dev` | `import pytest` (`tests/test_import_boundaries.py:16`) | `parametrize`, fixtures |
| hypothesis | generates many random cases to break a rule | PLAN glossary "Property-based test (Hypothesis)"; AGENTS.md §8 "Rules: ... hypothesis" | MPL-2.0 (licences.md 69) | `dev` | in `engine/tests/test_authority_proof.py` (`@given`, `@settings`, line 175) | `given`, `settings(max_examples=400)` |
| ast (stdlib) | parses source without running it | import checks | PSF | none | `import ast` (`tests/test_import_boundaries.py:12`) | `ast.parse`, `ast.walk` |

## 5. Contract versions this step introduced or changed
none here (the invariants are rules, not a contract). The decision contract's rules (step 0.6, contract 1.x) carry invariants 2–5 into `decision_problems()`.

---

## The table: invariant → enforcing tests

### 1. No LLM and no network calls in `engine/` (AGENTS.md line 121)
- `tests/test_import_boundaries.py:86` `test_engine_never_imports_network_or_llm_code` — fails if any `engine/` file imports `requests`, `httpx`, `aiohttp`, `urllib3`, `urllib.request`, `http.client`, `socket`, `ollama`, `openai`, `anthropic`, `transformers`, `torch`, `browser_use`, `playwright`, `selenium` (`BANNED_IN_ENGINE`, 40–56).
- `tests/test_import_boundaries.py:75` `test_area_imports_only_allowed_areas[engine]` — `engine/` imports only `common/`.
- **Limit:** static check of `import` statements only; no runtime test blocks sockets during scoring. Dynamic imports (`importlib.import_module`) would pass. "LLMs are allowed only in `actors/agents/` and `jobs/slow_lane/`" and "Prompt Guard ... only in `jobs/injection_scan/`" (line 121): no test enforces where else they may appear (only the engine is banned).

### 2. Machine learning can only tighten (line 122)
- `common/tests/test_decision_contract.py:175` `test_action_must_be_the_strictest_candidate`
- `common/tests/test_decision_contract.py:185` `test_hard_floor_is_the_rule_floor`
- `common/tests/test_decision_contract.py:190` `test_rule_floor_comes_from_the_ledger`
- `common/tests/test_decision_contract.py:196` `test_only_authority_and_authenticity_can_set_a_floor`
- `common/tests/test_decision_contract.py:215` `test_novelty_floor_can_only_tighten`
- `common/tests/test_decision_contract.py:313` `test_a_risk_can_never_make_a_payment_look_safer`
- `common/tests/test_decision_contract.py:320` `test_a_rule_carries_the_designs_minimum_action`
- `common/tests/test_reason_codes.py:60` `test_only_authority_and_authenticity_rules_set_floors`
- `engine/tests/test_authority_proof.py:177` `test_every_breach_gets_at_least_its_rules_floor` (Hypothesis, `max_examples=400`, line 175)
- `engine/tests/test_authority_proof.py:202` `test_every_failed_request_signature_blocks`
- `engine/tests/test_authority_proof.py:230` `test_every_authority_floor_in_the_catalogue_is_proved_here`
- `engine/tests/test_authenticity.py:124` `test_every_row_of_the_table_gets_exactly_its_floor`
- **Limit (status honesty):** there is no trained fusion model yet (PLAN 2.12 [ ]; `engine/score.py:225` `p_fraud = 0.5`), so "a model output never relaxes a rule" is proved on the decision structure (strictest of four) and on the authority/authenticity floors, not on a fusion model. Related but not this invariant: `training/tests/test_training.py:130` `test_calibration_may_soften_never_sharpen` (model A's temperature may only soften class probabilities).

### 3. Missing evidence is never evidence of safety (line 123)
- `common/tests/test_decision_contract.py:239` `test_unavailable_evidence_is_worth_zero`
- `common/tests/test_reason_codes.py:79` `test_unavailable_name_check_is_information_not_safety`
- `engine/tests/test_actor_features.py:81` `test_missing_is_none_never_zero`
- `engine/tests/test_actor_features.py:48` `test_a_base_only_log_gives_the_same_features` (base-only logs work)
- `engine/tests/test_actor_model.py:63` `test_no_model_on_disk_is_unavailable`
- **Gap:** "Absent fields ... widen uncertainty" and "a missing extended field never raises the score" — the planned `tests/test_invariants.py` (`tests/AGENTS.md`) does not exist; no test removes fields from a log and checks the trust score does not rise: no enforcing test found for that half.

### 4. Fail safe (line 124)
- `common/tests/test_decision_contract.py:201` `test_degraded_forces_a_step_up`
- `common/tests/test_decision_contract.py:209` `test_a_degraded_lane_has_no_score`
- `engine/tests/test_runtime.py:90` `test_a_slow_lane_is_degraded_but_its_rule_floor_still_blocks`
- `engine/tests/test_actor_model.py:110` `test_a_broken_actor_lane_degrades_to_a_step_up`
- `engine/tests/test_authenticity.py:242` `test_an_actor_lane_over_its_budget_lends_no_class`
- `engine/tests/test_review_fixes.py:47` `test_a_crafted_mandate_cannot_crash_its_way_down_from_block`
- `bank/tests/test_logging.py:227` `test_decision_actions_and_scorer_fail_safe` (an unreachable scorer → the bank steps up)
- `service/tests/test_service.py:75` `test_errors_are_http_errors_never_decisions`
- `service/tests/test_service.py:85` `test_a_decision_the_engine_cant_explain_is_a_503_never_a_decision`
- The reason text: `contracts/reason_codes.toml` line 624 `SCORING_DEGRADED`, template "Scoring degraded: {component} unavailable" (lane `runtime`, design p.22).

### 5. Reason codes on 100% of decisions, at least 3, all from the catalogue (line 125)
- `common/tests/test_decision_contract.py:247` (a free-written reason is rejected), `:252` (a reason must exist in the ledger), `:257` `test_at_least_three_reasons`, `:263` (an allow decision lists no risks), `:308` (code must be in the catalogue), `:325` (text = the catalogue sentence), `:330` (decision line from the catalogue), `:335` (counterfactual from the catalogue)
- `common/tests/test_reason_codes.py:23` `test_the_catalogue_is_valid`
- `engine/tests/test_goldens.py:45` `test_every_golden_decision_keeps_the_contract_and_cites_what_it_must`
- `decision_problems(...) == []` asserted on real engine decisions in `engine/tests/test_authenticity.py:129`, `engine/tests/test_authority_proof.py:182, 211`, `engine/tests/test_goldens.py:47, 67`, `engine/tests/test_review_fixes.py:56, 69`, `engine/tests/test_runtime.py:85, 103`, `service/tests/test_service.py:53`
- `evaluation/tests/test_latency.py:53` `test_a_refused_visit_is_listed_with_its_reason_not_dropped`
- The engine refuses to decide with fewer than 3 reasons (503 → bank step-up): `docs/decisions/scorer-before-training.md` line 29.
- **What "100%" means:** every decision the service returns passes `decision_problems()`; no metric over a dataset is computed yet ("Share of decisions with reason codes" is PLAN 4.6 [ ]).

### 6. No leakage (line 126)
- Labels never in logs: `common/tests/test_event_contract.py:85` `test_labels_can_never_ride_inside_a_log`; `engine/` may not import `simulation/` (boundary test).
- Scorer never reads the outcome: `engine/tests/test_state_view.py:42` `test_payment_outcome_is_never_read_by_the_scorer`; labels never depend on the scorer's decision: `simulation/tests/test_orchestrator_labels.py:140` `test_the_scorers_decision_never_changes_a_label`, `simulation/tests/test_humans.py:182`.
- Test split not read: `training/tests/test_training.py:81` `test_test_sessions_are_never_returned_unless_asked_for`; `simulation/tests/test_shortcuts.py:73` `test_only_real_train_and_validation_sessions_are_read`.
- Splits: `simulation/tests/test_dataset.py:133` `test_runs_keep_their_window_and_volunteers_sharing_a_customer_go_together`, `:146` (volunteer groups dealt 60/20/20), `:156` / `:163` (held-out style / framework outside test refused), `:172` (card and twin in two splits refused), `:287` `test_a_frozen_split_never_changes`, `:317` (frozen split refuses an edited file), `:344` `test_a_person_who_drove_part_of_a_run_stays_in_their_own_split`, `:363` (held-out framework in any segment).
- Generated data train only: `common/tests/test_label_contract.py:166` `test_generated_sessions_are_for_training_only`; `simulation/tests/test_generator.py:185` `test_copies_of_a_validation_parent_are_refused`, `:233` `test_generate_refuses_once_the_split_is_frozen`.
- **No enforcing test found** for: "Calibration, thresholds and tuning use the validation split only" (no test checks which split a calibrator was fitted on; fusion and isotonic don't exist yet); "The test split is touched once, after the freeze" (procedural, PLAN 4.5); "Memory replays from observed events in time order, never from labels" (structural: `jobs/` may import only `common/`; no direct test; memory 3.15 not built).

### 7. Actor-model features are behavioural (line 127)
- `engine/tests/test_actor_features.py:57` `test_who_the_actor_claims_to_be_never_changes_a_feature` (rewrites every identity field; same features)
- `engine/tests/test_actor_features.py:75` `test_the_feature_code_never_names_an_identity_field`
- `engine/tests/test_actor_model.py:93` `test_identity_fields_never_change_the_estimate`

### 8. Point-in-time state (line 128)
- `common/tests/test_state_store.py:31` `test_a_write_at_t_is_invisible_to_a_decision_at_t`, `:43`, `:51` `test_a_view_is_refused_once_the_store_holds_a_write_at_or_after_it`, `:60`, `:199`
- `engine/tests/test_state_view.py:64` `test_the_engine_only_reads_the_store`, `:78` `test_a_view_from_after_the_decision_is_refused`, `:86`
- `service/tests/test_service.py:58`, `:67`; `service/tests/test_store_review.py:74`, `:93`
- `common/tests/test_agent_registry.py:63` `test_a_revocation_counts_only_after_it_has_happened`
- `engine/tests/test_authenticity.py:273` `test_a_revocation_after_the_payment_never_shows`
- `common/tests/test_events_seen_by_scorer.py:23` `test_a_late_telemetry_batch_is_not_part_of_what_the_scorer_saw`

### 9. Reproducible (line 129)
- `engine/tests/test_runtime.py:110` `test_a_decision_replays_to_the_same_output_from_its_audit_record`, `:117`, `:125`
- `service/tests/test_service.py:141` `test_every_decision_leaves_an_audit_line_that_replays` (checks `input_sha256`)
- `tests/test_golden_sessions.py:52` `test_rebuilding_gives_identical_sessions`
- `simulation/tests/test_dataset.py:255` (building twice gives the same bytes); `simulation/tests/test_generator.py:134`
- `actors/bots/tests/test_bots.py:176` `test_bot_determinism`
- `simulation/tests/test_issue_mandate.py:132`; `simulation/tests/test_mandate_cli.py:49`; `tests/test_mandate_counters_end_to_end.py:133`
- Code: `engine/score.py` 272–281 (`input_sha256`; `versions`: contract, engine, models, rules, catalogue).

### 10. Synthetic data only; keystrokes as timing; scorer never sees raw names (line 130)
- `common/tests/test_event_contract.py:79` `test_a_keystroke_can_never_carry_the_key`, `:91` `test_unknown_fields_are_rejected`
- `bank/tests/test_logging.py:137` `test_server_privacy_and_input_validation`
- `tests/test_golden_sessions.py:193` `test_typed_personal_values_never_reach_the_log`
- `simulation/tests/test_world.py:99` `test_customers_are_synthetic_and_well_formed`, `:116` `test_every_payee_id_is_normalised_and_synthetic`
- `simulation/tests/test_registry.py:86` `test_operators_are_synthetic`
- `simulation/tests/test_humans.py:248` `test_the_public_placeholder_salt_is_refused`
- **No specific test found** for "the scorer never sees raw names, only the name-lookup result category" beyond the schema rejecting unknown fields (`:91`); the name-lookup job (3.13) is not built.

### 11. Fast (line 131)
- Nothing loads per request: `engine/tests/test_actor_model.py:39` `test_the_model_is_loaded_once_at_import`
- Budget: `evaluation/tests/test_latency.py:25` `test_the_goldens_are_scored_within_the_budget` (p95 ≤ 30 ms target, max < 100 ms limit), `:70` `test_a_huge_visit_is_cut_to_the_input_bound`, `:77`
- Bounded input: `common/tests/test_scoring_input.py:31` (pointer samples capped), `:39` (a long visit keeps its last window); `engine/tests/test_mandate_rules.py:51` `test_the_cache_stays_bounded`; `engine/tests/test_runtime.py:61`, `:77`; `bank/tests/test_payment_safety.py:104`; `engine/tests/test_actor_features.py:108`
- "No network calls": only the static import test (invariant 1).
- Measured (committed): `results/latency/latency.json` at HEAD, 556 visits × 50: p50 1.59 ms, p95 4.439 ms, max 8.647 ms. The working-tree copy (uncommitted, rewritten during this session) shows max 97.111 ms (§16).
- Known flake: CONTEXT §1 records `test_a_huge_visit_is_cut_to_the_input_bound` failing once under memory pressure (worst padded sample over 100 ms; passes alone); the lead's decision on it is pending (CONTEXT §1 "Three decisions waiting").

### 12. Fairness (line 132)
- `engine/tests/test_authenticity.py:141` `test_the_actor_class_alone_never_sets_more_than_a_step_up`
- `common/tests/test_reason_codes.py:73` `test_being_an_agent_is_never_a_penalty_by_itself`
- **No enforcing test found** for "Probes change nothing a person can see or hear" (probes are PLAN 4.2 [ ], not built). The fairness slices (screen readers, password managers; design p.8 anti-goals) are evaluation work (PLAN 4.7) and not computed.

### Summary count
| invariant | enforcing tests listed | gap noted |
|---|---|---|
| 1 | 2 | runtime network not tested; dynamic imports |
| 2 | 12 | no fusion model yet |
| 3 | 5 | "removing a field never raises the score" |
| 4 | 9 | none |
| 5 | 11 + 11 `decision_problems` call sites | dataset-wide share not computed |
| 6 | 20 | calibration split; single test run; memory from labels |
| 7 | 3 | none |
| 8 | 14 | none |
| 9 | 11 | none |
| 10 | 8 | raw names |
| 11 | 11 | network (static only) |
| 12 | 2 | probes |
(Counts are of the rows above, counted by hand from this file.)

---

## 6. Decisions
### Dinv-1: Rules enforced by tests, not by promise
- **Kind:** we decided (AGENTS.md §6 heading "never break these (tests enforce them)").
- **Options:** written rules; review; tests.
- **Choice:** tests.
- **Why:** LEARNING_LOG lines 24–25: "The rule is enforced by code, not by promise."
- **What would have broken with another option:** reasoning, not in the docs: a rule broken quietly in a later step would surface only in front of judges.
- **Assumption ids:** A3 (rule floor, `assumptions.md` 33–36), A4 (fairness, 38–43).
- **File:** `AGENTS.md`.

### Dinv-2: A property-based proof for the authority floors
- **Kind:** the design says (p.16: deterministic checks are the only "100%" claim; design p.7 "no claim of "100% reliable" is made except for the deterministic checks") and we decided (PLAN 2.10, line 485).
- **Options:** hand-written cases; generated cases.
- **Choice:** Hypothesis, 400 generated cases per run (`engine/tests/test_authority_proof.py:175`).
- **Why:** PLAN glossary: "the library generates thousands of random cases to try to break a rule".
- **What would have broken with another option:** not in the docs.
- **Assumption ids:** A3.
- **File:** `engine/tests/test_authority_proof.py`.

## 7. Numbers
| number | what it means | source |
|---|---|---|
| 12 | invariants | AGENTS.md 121–132 |
| 400 | generated cases per run in the authority proof | `engine/tests/test_authority_proof.py:175` |
| 15 | modules banned in `engine/` | `tests/test_import_boundaries.py` 40–56 |
| 30 ms / 100 ms | p95 target / hard limit in the latency test | `evaluation/tests/test_latency.py:25`; AGENTS.md line 131 |
| 899 | `def test_` functions in tracked `.py` files | `git grep -n -E "^\s*(async )?def test_" -- '*.py' ':!actors/attacks/cards' ':!data' \| wc -l`, this session |

## 8. Code excerpts worth showing (each at most ~25 lines)
### The authority proof
- **Where:** `engine/tests/test_authority_proof.py:175-193` at HEAD
- **Anchor:** `@settings(max_examples=400, deadline=None, suppress_health_check=[HealthCheck.too_slow])`
- **What it shows, line by line:** Hypothesis draws a mandate, a payment, today's count and the period's spend; the mandate must be well formed; the engine scores the visit on a golden view; the decision must pass the auditor; if nothing was broken, no rule floor may appear; otherwise the breached rule's code must be cited and both the hard floor and the final action must be at least that rule's `min_action` from the catalogue.

### Fairness
- **Where:** `engine/tests/test_authenticity.py:141-148`
- **Anchor:** `def test_the_actor_class_alone_never_sets_more_than_a_step_up():`
- **What it shows:** for each actor class (human, bot, LLM agent) forced via `mock.patch("engine.score.actor_estimate", ...)`, with no signature or mandate problem, the hard floor is `None` or `step_up`, never hold or block.

### Degraded forces a step-up
- **Where:** `common/tests/test_decision_contract.py:201-206`
- **Anchor:** `def test_degraded_forces_a_step_up(allowed):`
- **What it shows:** a decision with p_fraud 0.001 (would be allow) but `degraded=["context"]` comes out `step_up` and passes the auditor; deleting the degraded floor from the candidates makes the auditor complain.

## 9. Tests
- All listed in the table above.
- One test worth explaining line by line: `engine/tests/test_authority_proof.py:175-193`.
- Freeze: none here.
- Command run: none for this file (the researcher's two test commands went to the boundary test and the link check).

## 10. Try it
- `python kya.py test engine/tests/test_authority_proof.py` (pass-through to pytest, `kya.py` 330–332) — a targeted test, safe — not run in this session. (A bare `-k` run collects every test file, including `tests/test_doc_links.py`, which lists every `.md` in the repo.)
- `python kya.py test tests/test_import_boundaries.py` — run in this session; output in `0.1.md` §9 (13 passed).

## 11. What went wrong
| problem | how it was found | fix (commit) | the rule we keep now | source |
|---|---|---|---|---|
| A crafted mandate could crash the authority lane and turn a block into the degraded step-up | independent review of the scoring core | `engine/tests/test_review_fixes.py:47` (`31898af`/`454873e` per CONTEXT §1) | a crash must never soften a rule floor (invariant 4 serves invariant 2) | CONTEXT §1 scoring-core entry |
| Lone surrogates sent to `/events` poisoned a visit and softened a block to step-up | the 1.7 reviewer | strict JSON events, contract 1.10.1 (`ff4a98b`, `0ca64b0`) | only together with "payment fails closed" | CONTEXT §6 bank bug 3 |
| A test session's logs mixed into `data/raw/` | bug-fix round after 1.1 | root `conftest.py` (`3f14e9f`) | "a test session mixed into the training data would be a silent label leak" (`conftest.py` 3–4) | CONTEXT §6 |

## 12. Lessons (LEARNING_LOG / CONTEXT §7, with line numbers)
- CONTEXT §7: "Safe by accident isn't safe. If a rule must never read something (`payment_outcome`), skip it explicitly, even where today's data never trips it." (backs `engine/tests/test_state_view.py:42`).
- CONTEXT §7: "Get a subagent to review security code, giving it the code, not your conclusions."; CLAUDE.md: "Leakage, rule-floor and invariant risks are worth a subagent review".

## 13. Status honesty: what is not built, or in progress
- Fusion (2.12) not built: invariant 2 is proved on the decision structure and the rule floors only.
- Novelty (3.3) not built: novelty floor fixed at step-up (`engine/score.py:232`).
- Probes (4.2) not built: invariant 12's second half untested.
- Test run (4.5) not done: invariant 6's "touched once" is a procedure.
- Planned `tests/test_invariants.py`, `tests/test_contracts.py`, `tests/test_golden_end_to_end.py` do not exist.

## 14. Book material ideas
- **Diagrams:** a 12-row "rule → guard" matrix (rule, design page, test file, gap) coloured green/amber; a picture of "strictest of four" showing how a model can only push the action right (stricter); the import graph with the engine's banned list.
- **Toy example idea** (not written yet): a 10-line `strictest(cost_optimal, rule_floor, novelty_floor, degraded_floor)` showing a model answer of "allow" cannot beat a rule floor of "block". Could reuse `common.decision_math.strictest` directly instead.
- **Real example from our repo:** G04 and G07 block on their rule floors even with p = 0.5 (`docs/decisions/scorer-before-training.md` line 28).
- **Judge asks:**
  1. "Can your model ever let through what a rule blocks?" → No: the action is the strictest of four candidates (`common/tests/test_decision_contract.py:175`), and the authority proof checks 400 generated breaches per run (`engine/tests/test_authority_proof.py:177`).
  2. "What happens if a lane crashes?" → degraded, at least step-up, reason "Scoring degraded: <component> unavailable" (`test_degraded_forces_a_step_up`; `SCORING_DEGRADED`).
  3. "Do you penalise agents for being agents?" → The class alone sets at most step-up (`engine/tests/test_authenticity.py:141`); actor-class codes are info (`common/tests/test_reason_codes.py:73`).
  4. "How do you know the test set didn't leak?" → loaders skip test unless asked (`training/tests/test_training.py:81`); splits frozen and hash-pinned (`simulation/tests/test_dataset.py:287`). Honest gap: no test proves the single test run; it's PLAN 4.5.
- **Check yourself:** (1) Which invariant has no test for its second half because the feature isn't built? → 12 (probes). (2) Which test proves that identity fields don't change model A's estimate? → `engine/tests/test_actor_model.py:93`. (3) What does "missing" become in the actor features? → `None`, never 0 (`engine/tests/test_actor_features.py:81`).
- **Rebuild checklist outline:** n/a (spread across steps).
- **Screenshots needed:** none.
- **Chart data files:** none.
- **Estimated pages for this chapter:** 5–6.

## 15. Not computed (wanted, but no source exists)
- Share of decisions with reason codes over a dataset: not computed (PLAN 4.6).
- Fairness slices (assistive tech, password managers): not computed (PLAN 4.7).
- Whether invariant tests all pass at HEAD: not run (the full suite isn't run by researchers).

## 16. Looks wrong in the repo (report only, never fix)
- `tests/AGENTS.md` describes `tests/test_contracts.py`, `tests/test_golden_end_to_end.py` and `tests/test_invariants.py`; none exists. Its "a missing extended field never raises the score" check has no test anywhere.
- Invariant 1 is enforced only statically (imports), and invariant 11's "no network calls" relies on the same check.
- `results/latency/latency.json` in the working tree (uncommitted) has max 97.111 ms against the 100 ms hard limit; the committed file has 8.647 ms.
