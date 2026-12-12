# 2.11–2.13 Status: authenticity lane checks, evidence ledger and fusion v1, decision layer

Facts only, no prose. Every number and claim carries its source. "not computed" where none exists.

- **Status** (docs/PLAN.md; it changed while this note was written — read at 01:19 +0530, 2026-12-12):
  - **2.11 Authenticity lane checks: being closed right now, uncommitted.** HEAD `b1a2f6e` still has `### [~] 2.11` (`git show HEAD:docs/PLAN.md`); the working tree has `### [x] 2.11` (PLAN line 491) with a "Done 2026-12-12" line (493), a LEARNING_LOG entry (`docs/LEARNING_LOG.md` lines 834–855), `docs/decisions/authenticity-lane.md` (61 lines, untracked), B27 and a decisions-index line — **all uncommitted**. The code is committed (`9901e55`, `b64b0f5`; contract `e84ea03` + `b1a2f6e`). The brief called 2.11 [~]: true at HEAD; the working tree says [x]. The book should say whichever the lead commits.
  - **2.12 Evidence ledger and fusion v1: [ ]** (PLAN line 506; working tree adds a "From 2.11 (the review)" note, line 507). Not started: no fusion code anywhere (`git ls-tree -r HEAD engine/ training/`; `git grep -i "isotonic|LogisticRegression|ExplainableBoosting"` finds only a comment in `training/actor_model.py:29`). **p_fraud is fixed at 0.5** (`engine/score.py:225`).
  - **2.13 Decision layer: [~]** (PLAN line 512). Wired since the scoring core (2026-12-11); left: mixed-session segments (3.x) and real p_fraud (2.12) (PLAN line 514).
- **Built by:** the lead (commits by the lead's git user; CONTEXT §3 decision 20 "The lead does every task alone").
- **Pulled forward:** 2.13's wiring was built before training as the "scoring core" (`docs/decisions/scorer-before-training.md`; PLAN line 513 "Interim, 2026-12-11").
- **Design pages** (checked in scratch `pdftext/design-original.txt`):
  - p.14 (authenticity): "The authenticity lane proves which agent is acting, using open standards run locally." The table "Check / Outcome when it fails": "Request signature verifies — Block (forged identity)"; "Signing key equals agent_key_thumbprint in the mandate — Block: a stolen mandate used by another agent"; "Mandate signature verifies with the principal's key — Block"; "Request signature timestamps fresh, never reused — Block (replay)"; "Agent is unsigned (for example an agentic browser in the customer's own session) — No credit; with no mandate, a step-up minimum". Fairness guardrail on the same page: "The actor class alone can never trigger a block."
  - p.15: "Reputation. Kept per agent and per operator: sessions seen, confirmed incidents, how often it obeyed harmless hidden instructions, quality of its challenge answers, age. Counts are smoothed so a new agent starts near neutral rather than trusted." / "Behavioural continuity. An agent's timing and navigation fingerprint is compared with its own past sessions." Authority table first row: "Agent acting with no mandate — Step-up".
  - p.19 (2.12): "Evidence ledger. Each lane emits evidence items: a stable code, the lane, its points (a log-likelihood ratio), a plain-language template, an availability flag and the event IDs it cites." / "Fusion model. An additive model over lane outputs: logistic regression, or an Explainable Boosting Machine (EBM) where nonlinear shapes help. Where the direction is known, monotone constraints apply; for example, a larger mandate overage can never look safer. It is calibrated on the validation split (isotonic) into p_fraud."
  - p.19–21 (2.13): expected cost, strictest of four, trust score, reasons (AGENTS.md §1 summarises).
- **Brief pages:** not re-read for this note.

## 1. Sources read
- `docs/PLAN.md` lines 491–520 (working tree as of 01:19; `git diff docs/PLAN.md` for what is uncommitted).
- `docs/LEARNING_LOG.md` lines 834–855 (2.11 entry, uncommitted).
- `docs/decisions/authenticity-lane.md` (61 lines as of 01:19, untracked; an earlier 45-line version was read first), `docs/decisions/scorer-before-training.md` lines 40–50, `docs/decisions/assumptions.md` (B9 line 128; B27 in `git diff`), `docs/decisions/README.md` (`git diff`).
- `engine/lanes.py` (525 lines) and `engine/score.py` (303) at HEAD `b1a2f6e` (scratch copies `research/R2-D/lanes_b1a2f6e.py`, `score_b1a2f6e.py`); `engine/evidence.py` lines 20–37; `engine/tests/test_authenticity.py` (298 lines, 13 tests) at HEAD.
- `contracts/reason_codes.toml` at HEAD (scratch copy `reason_codes_b1a2f6e.toml`), `contracts/CHANGELOG.md` (`git diff e84ea03 b1a2f6e`).
- `git show --stat` of `9901e55`, `e84ea03`, `b64b0f5`, `b1a2f6e`.
- Design text p.14, p.15, p.19; `docs/CONTEXT.md` lines 124, 444, §5, §6; `pyproject.toml` lines 36–41.
- Golden amounts and expected bounds from `contracts/golden/G*/log.json` and `expected.json` (read with a one-off script this session).

- **Line numbers:** CONTEXT.md lines are those of `git show HEAD:docs/CONTEXT.md` (`b1a2f6e`); the lead was editing CONTEXT.md, PLAN.md and LEARNING_LOG.md (closing 2.11) while this note was written, so their working-tree lines may have moved. PLAN.md lines are the working tree's as of 01:19 on 2026-12-12.

## 2. Commits (oldest first; from `git log` and `git show --stat`)
| commit | subject | main files |
|---|---|---|
| `0956769` | Step 0.6: evidence and decision formats, shared decision maths | `common/decision_math.py` (2.13's cost, strictest and score maths) |
| `31898af` | Engine (a): rule lanes, evidence ledger and decision, without trained models | engine/evidence.py, lanes.py, score.py (2.13 wiring) |
| `4d2ab62` | Engine (c): fixes from the independent review | engine/lanes.py, score.py |
| `0564db3` | Step 2.8: actor model A, trained on the frozen split and wired into the actor lane | engine/actor_model.py, score.py (`agent_class` from model A) |
| `9901e55` | Step 2.11 (a): the authenticity lane's table, row by row | engine/lanes.py (+72), engine/score.py, engine/tests/test_authenticity.py (+208) |
| `e84ea03` | Contract 1.16.0: catalogue 1.2.0 wording, G06 logs no signature check | contracts/reason_codes.toml, CHANGELOG.md, golden G06, schemas |
| `b64b0f5` | Step 2.11 (b): fixes from the independent review | engine/lanes.py (+115/−), engine/score.py (+10), engine/tests/test_authenticity.py (+102) |
| `b1a2f6e` | Contract 1.16.0 (review): AGENT_UNSIGNED reads true when one request among signed ones was not | contracts/CHANGELOG.md, contracts/reason_codes.toml (one line each) |
| 2.12 | none | — |

## 3. Files and functions
Line numbers at HEAD `b1a2f6e` (the working tree's engine/, common/ and contracts/ match HEAD: `git diff --quiet HEAD -- engine common contracts` succeeded this session).

| file | its job | key functions / classes (name, line) |
|---|---|---|
| `engine/lanes.py` | the four rule lanes | `GATEWAY_FAILURES` (43: malformed/bad_signature → AGENT_SIGNATURE_INVALID, unknown_key → AGENT_KEY_UNKNOWN, revoked_key → AGENT_REVOKED, expired → AGENT_SIGNATURE_STALE, replayed_nonce → AGENT_SIGNATURE_REPLAYED), `CHECK_ORDER` (52: failed 0, absent 1, verified 2), `AUTOMATED = {"llm_agent", "scripted_bot"}` (63), `Check` (73), `check_of` (83), `Session` (106; `checks` 112, `actor_class` 114, `check` 117, `signed_mandate` 126), `payment_check` (140), `authority` (198; `MANDATE_ABSENT` 202–206), `authenticity` (277), `unsigned` (307), `registry_problem` (319), `reputation` (334) |
| `engine/score.py` | the scoring path (2.13) | `session_of` (62; `checks=[check_of(e) …]` 76), `exposure_of` (90), `decision_line` (104), `counterfactual` (135), `score_with_timings` (156): actor class handed to rule lanes (190–193), lane loop (194–218; broken authenticity lane → `AGENT_SIGNATURE_INVALID` 204–208), ledger sort by \|points\| (223), `p_fraud = 0.5` (225), four candidates (229–234), `strictest` (235), reasons ≤ 5, allow lists only non-negative (236), fewer than 3 → `ValueError` (237–238) |
| `engine/evidence.py` | one ledger item; points before fusion | `FLOOR_POINTS` (27: block −30, hold −20, step_up −12), `DIRECTION_POINTS` (28: risk −8, support 5, info 0, learned 0), `item` (31) |
| `common/decision_math.py` | built in 0.6 | `expected_costs` (32), `cost_optimal_action` (49), `strictest` (55), `trust_score` (63) |
| `engine/tests/test_authenticity.py` | the p.14 table proof | `VERDICTS` (50: 8), `MANDATES` (51: 4), `CLASSES` (52: 4), `visit` (76), `table_floor` (106–116), `every_case` (119), 13 tests (§9) |

What emits which authenticity code at HEAD (`git grep -l <code> HEAD -- engine/`): emitted by `engine/lanes.py`: AGENT_SIGNATURE_VERIFIED, the five `GATEWAY_FAILURES` codes, AGENT_KEY_MISMATCH, AGENT_UNSIGNED, AGENT_NEW, AGENT_REPUTATION_GOOD, AGENT_REPUTATION_POOR. **Never emitted:** OPERATOR_REPUTATION_POOR, AGENT_OBEYED_PROBES_BEFORE, AGENT_BEHAVIOUR_CHANGED (no match in engine/).

## 4. Libraries and tools
| library | what it is | why chosen / what was rejected (source) | licence (source) | pyproject extra | import line as written (path:line) | the 1–2 functions we use |
|---|---|---|---|---|---|---|
| (2.11) none new | signature checks reuse `common/` (Ed25519 via `cryptography`, 1.1) | — | — | — | — | `mandate_signature_valid` (in `Session.signed_mandate`, `engine/lanes.py:125-132`) |
| (2.12, planned) scikit-learn | logistic regression, isotonic calibration | design p.19; AGENTS.md §8 lists it | not checked here | `models` (pyproject line 39) | none yet | not used yet |
| (2.12, planned) interpret | EBM | design p.19 "or an EBM where nonlinear shapes help"; AGENTS.md §8 lists it | not checked here | **not in pyproject.toml** (lines 36–41 list numpy, scikit-learn, lightgbm only) | none | not used |

## 5. Contract versions this step introduced or changed
- **1.16.0** (catalogue 1.2.0), `e84ea03` then reworded in place by `b1a2f6e` ("1.16.0 had not left this machine; same version"):
  - `AGENT_KEY_MISMATCH` template → "The request was not signed by the key the mandate names (a stolen mandate)" (now also a genuine mandate on an unsigned request).
  - `AGENT_UNSIGNED` template → "Not every request was signed by an agent, so no agent identity is verified" (`b1a2f6e`; the `e84ea03` wording was "No request carried an agent signature, so no agent identity is verified").
  - Golden G06 has no `agent_identity` event (the real gateway logs none for an agent in the customer's own browser); its `MANDATE_ABSENT` comes from the actor lane alone.
  - Codes, lanes and floors unchanged (CHANGELOG 1.16.0 entry).

## 6. Decisions
### D2.11-1: Which drivers need a mandate (B27, uncommitted)
- **Kind:** design says (p.14 last row; p.15 "Agent acting with no mandate — Step-up") + the lead chose "both automated classes count" (`authenticity-lane.md` line 11: "**Both automated classes count** (`llm_agent` and `scripted_bot`; the lead's choice)").
- **Options:** agent requests only (a gateway check present); + actor class `llm_agent`; + `scripted_bot`.
- **Choice:** `agent = bool(s.checks) or s.actor_class in AUTOMATED` → `MANDATE_ABSENT` (step-up) (`engine/lanes.py:205-206`).
- **Why:** "an agent in the customer's own browser leaves none [no signature check]. Only its behaviour shows it is there" (`authenticity-lane.md` line 11); "a mandate is the customer's delegation to any software" (same line).
- **What would have broken with another option:** with gateway checks only, G06 (agent in the customer's browser, no signature check since 1.16.0) would get no "no mandate" floor (`authenticity-lane.md` line 23).
- **Guardrail:** the floor is a step-up, so the class alone never blocks (p.14 fairness); `test_the_actor_class_alone_never_sets_more_than_a_step_up` (test line 141). A degraded actor lane sets no class (`engine/score.py:190-193`; test line 242).
- **Assumption ids:** B27 (uncommitted line in `docs/decisions/assumptions.md`).

### D2.11-2: A genuine mandate on an unsigned request is a stolen mandate
- **Kind:** the lead chose (reverses a known limit "left as is" on 2026-12-11, CONTEXT §6 first bullet; `authenticity-lane.md` line 12 "the lead took it in this step, where its row belongs").
- **Options:** leave as a known limit (`AGENT_UNSIGNED` info only; blocked only when cost decides, from ₹3,500: CONTEXT §6) vs block under p.14 row 2.
- **Choice:** `AGENT_KEY_MISMATCH` (block) when `s.signed_mandate` exists and no check verified (`engine/lanes.py:313-316`).
- **Why:** p.14 row 2: "no key signed, so not the key the mandate names" (`authenticity-lane.md` line 12).
- **What would have broken with another option:** a thief replaying a customer's genuine mandate without signing got no rule floor (CONTEXT §6).

### D2.11-3: Re-check the registry at the decision moment
- **Kind:** we decided (PLAN line 503 "From 1.8"; `authenticity-lane.md` item 3).
- **Choice:** every verified check in the visit is re-read from the store's item 5 as of T: unknown or not on the card → `AGENT_KEY_UNKNOWN`; revoked before T → `AGENT_REVOKED` (`registry_problem`, `engine/lanes.py:319-331`; loop 293–295).
- **Why:** "a revocation the bank had not loaded, or a key KYA doesn't know as this agent's, still blocks" (docstring 320–323).

### D2.11-4: Which check speaks for the payment (the 1.9 race)
- **Kind:** the lead chose "closed without a contract field" (`authenticity-lane.md` item 4, line 14); the rule was widened by the review fix `b64b0f5`.
- **Options:** a contract field linking each request's events (CONTEXT line 444) vs a rule over the visit's checks.
- **Choice at HEAD:** `payment_check` = the **worst** check in the visit, failed before unsigned before verified, the latest of equals (`engine/lanes.py:140-155`); when every check verified, each is held to the registry and the mandate's key (277–301).
- **Why:** "Everything in a visit shares its cookie, so any weaker check in it speaks for its payments" (docstring 147–148); "No recorded visit mixes verdicts, so this costs no genuine agent anything" (149–150; `authenticity-lane.md` table row "Visits mixing signature verdicts | 0").
- **What would have broken with another option:** before `b64b0f5`, only failed checks were promoted: "unsigned software holding a stolen mandate [could] sit behind the owner's signed request" (`b64b0f5` message).
- **Known limit:** "A failed check anywhere in the visit blocks its later payments, and an unsigned one blocks a mandate's, even when the payment's own request verified" (`authenticity-lane.md` line 61).

### D2.11-5: AGENT_UNSIGNED on every unsigned visit
- **Kind:** we decided (builder detail, `authenticity-lane.md` line 21).
- **Choice:** cited on every unsigned visit, a person's own included; info, 0 points.
- **Why:** "Limiting it to visits where an agent drives left 13 recorded human visits with no payment below the 3-reason minimum (the scorer refuses those)" (line 21). LEARNING_LOG line 848: "count on every recorded visit before removing one".

### D2.11-6: Behavioural continuity and reputation counts moved to PLAN 3.16
- **Kind:** the lead chose (PLAN line 492 "Behavioural continuity and reputation counts are PLAN 3.16 (the lead, 2026-12-12)"; `authenticity-lane.md` line 17).
- **Consequence:** the lane reads item 9 if it holds counts (`reputation`, `engine/lanes.py:334-349`), but "nothing writes it outside the goldens yet" (line 17).

### D2.12 (not taken yet): which fusion model
- **Kind:** design says (p.19): logistic regression, or EBM where nonlinear shapes help; monotone constraints where the direction is known; isotonic on validation. PLAN line 509 names logistic regression for v1.
- **Choice:** not made; nothing built. One constraint already written for it (PLAN line 507, from the 2.11 review): "Use the class once in fusion's features, and add a test that the class alone, everything else neutral, can't make a block the cheapest action".
- **Meanwhile:** B9 (`assumptions.md` line 128): "If the fusion step fails, `p_fraud` = 0.5 (no information), `fusion` is listed as degraded, and the action is at least step-up." The engine lists `fusion` in `NOT_BUILT` (`engine/score.py:35`) and adds it to `degraded` on every decision (221).

### D2.13-1: The novelty floor while novelty is not built
- **Kind:** we decided (code comment `engine/score.py:232`: `"novelty_floor": "step_up",  # novelty not built: unknown counts as unlike training`).
- **Why:** invariant 3 (missing evidence is never evidence of safety).

## 7. Numbers
| number | what it means | source |
|---|---|---|
| 1,040 | combinations scored by the table proof: (1 + 8²) verdict pairs on G02's two checks (or none) × 4 mandates × 4 classes | `engine/tests/test_authenticity.py:50-52, 119-121`; `authenticity-lane.md` line 40; arithmetic 65 × 16 = 1,040 |
| 13 | tests in `test_authenticity.py`, all passing | run this session (§9) |
| 378 | train + validation real visits replayed for 2.11's data table | `authenticity-lane.md` line 25 |
| 55 / 36 / 35 / 43 (27 with a payment) / 0 / 0 | human payments (no floor) / unsigned AI-agent payments with no mandate (step-up) / bot payments with no mandate (step-up) / signed agent visits (unchanged) / unsigned requests with a mandate / visits mixing verdicts | `authenticity-lane.md` lines 29–34 |
| 3 | fewest reasons on any of those visits | `authenticity-lane.md` line 36 |
| 0.02–0.96 | model A recall on left-out frameworks (bounds the "no mandate" floor for unsigned agents) | `authenticity-lane.md` line 59 |
| 95 codes; 14 authenticity, 16 authority | catalogue 1.2.0 | tomllib count this session on HEAD's `contracts/reason_codes.toml` |
| floors: authenticity block 6; authority block 8, hold 2, step_up 4 | `min_action` counts | same count |
| −30 / −20 / −12; −8 / +5 / 0 | pre-fusion points for block / hold / step_up floors; risk / support / info | `engine/evidence.py:27-28` |
| 0.5 | p_fraud on every decision until 2.12 | `engine/score.py:225` |
| 50 | trust score at p = 0.5 | `trust_score(0.5)` run this session (costs.out) |
| ₹28 → allow, ₹29 → step-up | cost-optimal at p = 0.5 (allow 14.00 vs step-up 14.20 at ₹28; 14.50 vs 14.35 at ₹29) | costs.out (below) |
| ₹649 → step-up, ₹650 → hold | step-up 107.35 < hold 107.45 at ₹649; tie 107.50 at ₹650 goes to the stricter | costs.out; ties → stricter (CONTEXT §5, 0.6) |
| ₹3,499 → hold, ₹3,500 → block | hold 249.95 < block 250.00; tie 250.00 at ₹3,500 | costs.out |
| ₹1,840 → hold | G01 and G02 amount (both expect allow); costs allow 920, step-up 286, hold 167, block 250 | goldens' `log.json` / `expected.json` read this session; costs.out |
| ₹93,629 → block | login-only exposure when balance is not in the store | `engine/score.py:38, 99-101`; costs.out |

Cost check (run this session from `D:\KYA` with `.venv\Scripts\python.exe`, script `research/R2-D/costs.py`, which imports `common.decision_math` read-only):
```
trust_score(0.5) = 50
A=    28  cost_optimal=allow    allow=14.00 step_up=14.20 hold=76.40 block=250.00
A=    29  cost_optimal=step_up  allow=14.50 step_up=14.35 hold=76.45 block=250.00
A=   649  cost_optimal=step_up  allow=324.50 step_up=107.35 hold=107.45 block=250.00
A=   650  cost_optimal=hold     allow=325.00 step_up=107.50 hold=107.50 block=250.00
A=  1840  cost_optimal=hold     allow=920.00 step_up=286.00 hold=167.00 block=250.00
A=  3499  cost_optimal=hold     allow=1749.50 step_up=534.85 hold=249.95 block=250.00
A=  3500  cost_optimal=block    allow=1750.00 step_up=535.00 hold=250.00 block=250.00
A= 93629  cost_optimal=block    allow=46814.50 step_up=14054.35 hold=4756.45 block=250.00
…
```
- So with p = 0.5 the action is never allow (the degraded and novelty floors are step-up), is hold from ₹650 and block from ₹3,500 — matching CONTEXT §1 "hold above ~₹650, block above ~₹3,500, so legitimate goldens G01 and G02 are held".

**The authenticity lane's codes and floors (catalogue 1.2.0 at HEAD `b1a2f6e`)**
| code | toml line | direction | min_action | design | template | emitted at HEAD? |
|---|---|---|---|---|---|---|
| AGENT_SIGNATURE_VERIFIED | 145 | support | — | p.14 | Agent identity verified by signature | yes |
| AGENT_SIGNATURE_INVALID | 151 | risk | block | p.14 | The agent's request signature does not verify (forged identity) | yes |
| AGENT_KEY_MISMATCH | 158 | risk | block | p.14 | The request was not signed by the key the mandate names (a stolen mandate) | yes |
| AGENT_KEY_UNKNOWN | 165 | risk | block | p.14 | The request was signed with a key that is not in the agent registry | yes |
| AGENT_REVOKED | 172 | risk | block | p.14 | The agent's registration was revoked on {revoked_on} | yes |
| AGENT_SIGNATURE_STALE | 179 | risk | block | p.14 | The agent's request signature is out of date | yes |
| AGENT_SIGNATURE_REPLAYED | 186 | risk | block | p.14 | A signed request was replayed: its one-time value was used before | yes |
| AGENT_UNSIGNED | 193 | info | — | p.14 | Not every request was signed by an agent, so no agent identity is verified | yes |
| AGENT_NEW | 199 | risk | — | p.15 | Agent has no history at this bank | yes (only if item 9 says 0 sessions) |
| AGENT_REPUTATION_GOOD | 205 | support | — | p.15 | Agent has {sessions} earlier sessions here with no incidents | yes (≥ 10 sessions, 0 incidents) |
| AGENT_REPUTATION_POOR | 211 | risk | — | p.15 | Agent had {incidents} incidents in {sessions} earlier sessions | yes (incidents > 0) |
| OPERATOR_REPUTATION_POOR | 217 | risk | — | p.15 | The agent's operator had {incidents} incidents across its agents | no |
| AGENT_OBEYED_PROBES_BEFORE | 223 | risk | — | p.15 | This agent obeyed hidden page instructions in {count} earlier sessions | no |
| AGENT_BEHAVIOUR_CHANGED | 229 | risk | — | p.15 | The agent behaves very differently from its own past sessions; different software may be using its key | no |
- Related authority codes: `MANDATE_ABSENT` (line 31, step_up, p.15, "An agent is acting without a signed mandate from the customer"); `MANDATE_SIGNATURE_INVALID` (line 45, block, p.15; p.14 row 3 is checked in the authority lane, `engine/lanes.py:212-213`); `MANDATE_MALFORMED` (line 38, block).

## 8. Code excerpts worth showing (each at most ~25 lines)
### Which check speaks for the payment
- **Where:** `engine/lanes.py:140-155` at HEAD `b1a2f6e`
- **Anchor:** `def payment_check(checks: list[Check]) -> Check | None:`
- **What it shows, line by line:** 141–151 the race explained in the docstring; 152–153 no check → None (unsigned); 154 the worst verdict by `CHECK_ORDER`; 155 the latest check with that verdict.

### The p.14 table, row by row
- **Where:** `engine/lanes.py:277-304` at HEAD `b1a2f6e` (28 lines; trim the comment at 302–303 with "…")
- **Anchor:** `def authenticity(s: Session, view: StateView) -> list[dict]:`
- **What it shows, line by line:** 279–282 no check or unsigned → `unsigned()` (row 5, and row 2 for a genuine mandate); 283–289 a failed check → its block code, with the revocation date read as of T; 293–295 every verified check re-read in the registry; 296 credit; 297–301 any check not the mandate's key or agent → `AGENT_KEY_MISMATCH`; 304 reputation last, so a bad record costs only reputation evidence.

### The test's own copy of the table
- **Where:** `engine/tests/test_authenticity.py:106-116` at HEAD
- **Anchor:** `def table_floor(verdicts: tuple[str, ...] | None, mandate: str, actor: str) -> str | None:`
- **What it shows:** the expected floor written independently of the lane: any failed → block; forged or other-key mandate → block; genuine mandate with no check or any unsigned → block; no mandate and (a check or an automated class) → step_up; else none.

### Strictest of four with p_fraud = 0.5 (2.12 / 2.13)
- **Where:** `engine/score.py:221-235` at HEAD `b1a2f6e`
- **Anchor:** `    degraded += NOT_BUILT`
- **What it shows:** fusion always degraded; ledger sorted by |points|; `p_fraud = 0.5`; costs; rule floor = strictest `min_action`; novelty and degraded floors step_up; the action = strictest of the four.

## 9. Tests
- `engine/tests/test_authenticity.py` (13 tests): `test_every_row_of_the_table_gets_exactly_its_floor` (124; every one of 1,040 cases passes `decision_problems()` and gets exactly `table_floor`; every authenticity floor in the catalogue is reached, line 138); `test_the_actor_class_alone_never_sets_more_than_a_step_up` (141); `test_an_earlier_failed_check_speaks_for_a_payment_whose_own_check_verified` (151); `test_a_genuine_mandate_on_an_unsigned_request_is_a_stolen_mandate` (159); `test_a_second_agent_signing_in_the_same_visit_is_not_the_mandates_agent` (182); `test_every_verified_check_in_the_visit_is_checked_in_the_registry` (189); `test_a_check_the_gateway_never_writes_never_verifies` (208); `test_an_authenticity_lane_that_breaks_still_blocks_a_signed_visit` (227); `test_an_actor_lane_over_its_budget_lends_no_class` (242); `test_a_revocation_the_gateway_had_not_seen_still_blocks` (264); `test_a_revocation_after_the_payment_never_shows` (273); `test_a_key_the_store_does_not_know_as_this_agents_blocks` (280); `test_a_key_dropped_from_the_agents_card_blocks` (292).
- 2.13: `decision_problems()` runs on every golden (`engine/tests/test_goldens.py:47, 67`), on the authority proof's generated cases (`engine/tests/test_authority_proof.py:182, 211`), on the 1,040 authenticity cases (test line 129), and in `test_runtime.py`, `test_review_fixes.py`, `service/tests/test_service.py:53`. **No test runs it on every validation session** (PLAN line 516 asks for it); 2.11's 378-visit replay was a one-off (`authenticity-lane.md` line 36).
- **How a freeze is enforced:** none.
- **Command run (2026-12-12, HEAD `b1a2f6e`, engine/common/contracts identical to HEAD; output saved in scratch `research/R2-D/test_run2.txt`):**
  ```
  > D:\KYA\.venv\Scripts\python.exe -m pytest -q engine/tests/test_authenticity.py -v
  platform win32 -- Python 3.13.17, pytest-9.2.0, pluggy-1.7.0
  collected 13 items
  engine\tests\test_authenticity.py .............                          [100%]
  ============================= 13 passed in 6.06s ==============================
  ```
  (`python kya.py test engine/tests/test_authenticity.py -v`; kya.py passes options to pytest.)

## 10. Try it
- `python kya.py test engine/tests/test_authenticity.py -v` — safe (read-only) — run this session, output in §9.
- `python kya.py test -k test_goldens` — safe; not run this session (test budget used).
- No command exists for 2.12 (not built). The 378-visit replay in `authenticity-lane.md` has no command in `kya.py` (not found; it reads recorded logs, so it would need care with the guarded paths in any case).

## 11. What went wrong
| problem | how it was found | fix (commit) | the rule we keep now | source |
|---|---|---|---|---|
| Only failed checks were promoted over the payment's own check: unsigned software with a stolen mandate could hide behind the owner's signed request; only the last verified check was held to the registry and mandate key | independent review | worst check speaks (failed, unsigned, verified); every verified check checked (`b64b0f5`) | any weaker check in a visit speaks for its payments | `b64b0f5` message; `engine/lanes.py:140-155, 290-301` |
| A check the gateway never writes (no details, unknown verdict, verified with no key, odd reason) raised outside every lane → mandate block became the service's 503 step-up | independent review | `check_of` reads each check once, safely; such a check fails as malformed; "absent" no longer a failure reason (`b64b0f5`) | a check that can't be read never verifies (invariant 3) | `engine/lanes.py:83-102`; test line 208 |
| A broken authenticity lane on a signed visit fell to the degraded step-up | independent review | adds `AGENT_SIGNATURE_INVALID` (block), as the authority lane already did with `MANDATE_MALFORMED` (`b64b0f5`) | a check that can't be carried out never verifies | `engine/score.py:204-208`; test line 227 |
| `failed` with reason `absent` set no floor (nit; the schema forbids it) | independent review (point 4) | `absent` is a verdict, not a failure reason (`b64b0f5`) | — | `authenticity-lane.md` line 49 |
| The class-only `MANDATE_ABSENT` carries −12 points while the class's probabilities will also feed fusion (risk for fusion) | independent review (point 5) | **not changed**: at 0 points the floor's own reason "would rank last and could drop out of the five shown"; written into PLAN 2.12 (line 507): use the class once in fusion's features, and test that the class alone can't make block the cheapest action | p.14 "The actor class alone can never trigger a block" | `authenticity-lane.md` line 50; PLAN line 507 |
| `AGENT_UNSIGNED` said "No request carried an agent signature" — false on a visit with one unsigned request among signed ones | review | reworded, same version 1.16.0 (`b1a2f6e`) | a sentence must be true of every visit it is cited on | `b1a2f6e` message; CHANGELOG |
| Golden G06 carried an `absent` signature check the real bank never writes | building 2.11 | removed (contract 1.16.0, `e84ea03`) | goldens can be tidier than the real system (CONTEXT §7) | `authenticity-lane.md` line 22 |

## 12. Lessons (LEARNING_LOG / CONTEXT §7, with line numbers)
- 2.11 (LEARNING_LOG, uncommitted): line 847 "check which events the real bank writes before trusting a golden's floor"; line 848 "an info item can be what keeps a decision at 3 reasons … count on every recorded visit before removing one"; line 849 "when closing a race, list every way the hidden request could differ (failed, unsigned, another key, a revoked agent)"; line 850 "read a record once, safely, into a small type, and let the lanes use only that"; line 851 (tooling: byte-order marks in commit message files).
- Key idea (line 843): "a payment is only as trustworthy as the weakest request in its visit, because they all share one cookie."
- 2.12: none (not started). 2.13: the scoring core's lessons, LEARNING_LOG lines 573–577.

## 13. Status honesty: what is not built, or in progress
- **2.11 [~]:** built and tested (the five p.14 rows; MANDATE_ABSENT from the class; registry re-check; race rule). Not built: behavioural continuity (`AGENT_BEHAVIOUR_CHANGED`), operator reputation, probe-obedience history, reputation **counts** (moved to PLAN 3.16; nothing writes item 9 outside the goldens). The step's close (PLAN [x], LEARNING_LOG, decision record, B27) is in the working tree, uncommitted, as of 01:19 on 2026-12-12.
- **2.12 [ ]:** no ledger-to-fusion model, no calibration, no `p_fraud` other than 0.5. Points in the ledger are fixed pre-fusion values (`engine/evidence.py:27-28`), not learned log-likelihood ratios. `interpret` (EBM) is not in `pyproject.toml`. CONTEXT line 124 sets the plan: replay train + validation through the lanes on a time-ordered store, leaving out test-split observe writes and copies.
- **2.13 [~]:** built: cost of each action, strictest of four, trust score, ranked reasons (≥ 3, allow lists only non-negative), decision line, counterfactual, `agent_class` from model A. Not built: mixed-session segments (one segment per visit, `engine/score.py:257`), real p_fraud (2.12), novelty (`novelty: 1.0`, line 256), agent challenge (`agent_challenge: None`, line 271), `decision_problems()` over every validation session, and a "100% catalogue coverage" test as PLAN line 520 words it (floor coverage is tested for authority and authenticity only: `test_authority_proof.py:233`, `test_authenticity.py:138`).
- **Consequence today:** every decision is at least step-up; nothing is ever allowed; G01 and G02 (expected allow) are held (₹1,840 at p = 0.5). The 2.11 floors show in `hard_floor`, not yet in the action (`authenticity-lane.md` line 36).
- No test metric of any kind exists.

## 14. Book material ideas
- **Diagrams:**
  - table → code — the five p.14 rows mapped to `GATEWAY_FAILURES`, `AGENT_KEY_MISMATCH`, `MANDATE_SIGNATURE_INVALID` (authority lane), `AGENT_SIGNATURE_STALE/REPLAYED`, `unsigned()` + `MANDATE_ABSENT`.
  - flowchart — `payment_check`: checks in a visit → worst verdict → which row applies.
  - line chart — expected cost of the four actions vs amount at p = 0.5 with crossovers ₹28/29, ₹650, ₹3,500 (data: scratch `research/R2-D/costs.out`).
  - status map — design p.12–21 boxes coloured built / partly built / not built for 2.11–2.13.
- **Toy example idea** (runnable, not our code; based on the scratch `toy_costs.py` run earlier this session): the cost matrix at p = 0.5 picks allow at ₹20, step_up at ₹500, hold at ₹1,840, block at ₹5,000.
- **Real example from our repo:** G07 (stolen mandate, `AGENT_KEY_MISMATCH` block); G06 (agent in the customer's browser, `MANDATE_ABSENT` from model A alone); G02 (the proof's base case).
- **Judge asks:**
  1. (LEARNING_LOG lines 853–854 has the lead's own wording) "An agent in my own browser doesn't sign. How do you know it's there?" — only behaviour (model A); then the no-mandate step-up (B27; `engine/lanes.py:205-206`); recall on unseen frameworks 0.02–0.96, so the novelty floor (not built) must catch the rest.
  2. "Can the actor class block a person?" — no: the most it sets is a step-up (`test_the_actor_class_alone_never_sets_more_than_a_step_up`).
  3. "Why is your trust score 50 on everything?" — fusion (2.12) is not built; p_fraud = 0.5 by B9; trust score 50.
  4. "Two requests in one visit, one forged?" — the worst check speaks for the payment (`payment_check`).
  5. "Is your 1,040-case proof a sample?" — no, the space is finite and every combination is scored (test docstring lines 7–8).
- **Check yourself:**
  1. Q: Which lane checks p.14 row 3 (mandate signature)? A: authority (`MANDATE_SIGNATURE_INVALID`, `engine/lanes.py:212-213`).
  2. Q: At p = 0.5, what does a ₹650 payment get from cost alone, and why? A: hold: step-up and hold tie at 107.50, ties go to the stricter.
  3. Q: Why is `AGENT_UNSIGNED` info, not risk? A: it is cited on people's own visits too; info is 0 points (`authenticity-lane.md` line 20).
- **Rebuild checklist outline:** (1) `check_of` + `Check` → test line 208; (2) `payment_check` → tests 151, 182; (3) `authenticity` rows → test 124; (4) `unsigned` + `MANDATE_ABSENT` from class → tests 141, 159, 242; (5) `registry_problem` → tests 189, 264, 273, 280, 292; (6) broken lane → test 227. Done when `python kya.py test engine/tests/test_authenticity.py` shows 13 passed.
- **Screenshots needed:** none essential; optionally a service decision JSON showing `hard_floor` vs `action` for an unsigned agent payment (main session only).
- **Chart data files:** scratch `C:\Users\tejas\AppData\Local\Temp\claude\s\298220066334\scratchpad\research\R2-D\costs.out`; the 378-visit table in `docs/decisions/authenticity-lane.md` lines 27–34.
- **Estimated pages:** 2.11: 3–4; 2.12: 1 (status only); 2.13: 2–3. Total 5–7.

## 15. Not computed (wanted, but no source exists)
- Any fusion result, calibration curve, real p_fraud or trust-score distribution: not computed (2.12 not built).
- 2.11's floors on the test split: not computed (and must not be, before PLAN 4.5).
- `decision_problems()` over every validation session: not computed in any committed test.
- How often the `b64b0f5` worst-check rule changes a recorded decision: `authenticity-lane.md` says 0 visits mix verdicts (line 34; line 14 "No recorded visit mixes verdicts or keys"); not recomputed this session.
- Latency effect of the 2.11 registry re-check: not separated. The rules row went 1.514 → 1.728 ms p95 between the committed and the uncommitted latency files; `authenticity-lane.md` line 55 says "the registry re-check of every verified check adds a little to it" (no separate measurement).

## 16. Looks wrong in the repo (report only, never fix)
- (Fixed by the lead during this research: the first 45-line `authenticity-lane.md` quoted the old `AGENT_UNSIGNED` sentence and described the race rule as "a failed check anywhere"; the 01:19 version and PLAN line 493 match the code. Nothing left to report there.)
- Everything that closes 2.11 (PLAN [x], LEARNING_LOG 834–855, the decision record, B27) is uncommitted while the code is committed; CONTEXT.md is not yet updated (its header still reads "after 3.20, 2.15 (closed) and 2.8").
- CONTEXT §6 first bullet still lists "a genuine mandate on an unsigned request … has no rule floor" as a known limit "left as is"; 2.11 reversed it (`authenticity-lane.md` line 12). CONTEXT line 444 still says "decide whether to close the race … with a contract field".
- CONTEXT §5 says "The contract is at v1.14.0; the catalogue is at 1.1.0" with 93 codes; HEAD is contract 1.16.0, catalogue 1.2.0, 95 codes.
- `engine/lanes.py:276` labels the authenticity lane "(p.15-16)" and line 197 labels authority "(p.14-15)"; the design has the authenticity table on p.14 and the authority table on p.15 (PLAN line 491 and the catalogue's `design = "p.14"` agree with the design).
- `MANDATE_ABSENT`'s template ("An agent is acting without a signed mandate from the customer") is now also cited for scripted bots (D2.11-1); "agent" there means any software. Wording only.
- PLAN line 509 names logistic regression for fusion v1 while AGENTS.md §8 lists `interpret` (EBM) as an approved dependency that is not in `pyproject.toml`; not wrong, but 2.12 will need the lead's call if EBM is wanted.
