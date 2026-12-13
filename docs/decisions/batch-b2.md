# B2, the card batch: more attack-card fraud without touching v1

- **Date:** 2026-12-12, after the results freeze (tag `results-freeze-faca1c00`). The lead approved
  the plan, chose a pilot of operator lines 2 and 3 first, and a full batch of about 480 Haiku runs.
- **Code:** `simulation/orchestrator/` (`schedule.py` `BatchOptions`, `plan.py` `WINDOWS_B2`,
  `runner.py` prior world and carried state, `diagnose.py`), `actors/agents/models.py` (`OPERATORS`).
  Tests: `simulation/tests/test_batch_b2_plan.py`, `test_batch_b2_runner.py`,
  `actors/agents/tests/test_claude_agents.py`.

## 1. Why

v1 has 3 card-attack fraud sessions out of 66 attack runs, 1 of them in train or validation. From
B1's run records (counts only): B1 ran about a quarter of the cards (`--scale 0.5` ×
`--agent-share 0.5`); under operator line 1, 24 of 40 attack sessions did nothing at all; under
line 2, 5 of 21 did nothing and 2 of 21 ended in fraud. No agent crashed (every exit code 0).

## 2. What keeps v1's results exactly as frozen

1. **Its own data root, `data/b2/`** (git-ignored): `kya.py merge --data-dir data/b2`. Nothing of B2
   is written to `data/raw`, `data/labels`, `data/splits`, `data/runs.jsonl` or
   `data/state/run_world.json`; merging a B2 outbox into `data/` is refused (another batch).
2. **After B1 on the timeline:** train 1 Jan–6 Feb, validation 6–18 Feb, test 18 Feb–3 Mar 2027.
   The store's point-in-time rule means v1's sessions see nothing of B2.
3. **No change to the engine, service, models, results or evaluation.**
4. **Every card keeps B1's window** (`card_window(card, "B1")`), so no card crosses splits; no card
   text is read to do it.
5. **A card's attack and twin share agent, model and operator line** (one coin per card), so the
   line can't hint at the label. `actor.out` and the run record name the line.
6. **Retraining later is fusion only, and gated** (v2): kept only if it matches or beats
   `fusion-1.0.0` on v1 validation and beats it on B2 validation; judged once on B2 test.

## 3. The batch

- **Cards only**, all of them, numbered from R-05001 (B1 ends at R-00564), so run seeds and sign-up
  number blocks never collide. Train and validation cards run 2 attacks and 2 twins per setup
  (`--attack-repeats 2`), test cards once; each run on another customer.
- **No midscene** (no local vision model): screenshot-only cards go to the other two readers.
- **Probes on** (`--probes`: the plan, not the shell, sets `KYA_PROBES=1` on each bank).
- **B1's end state:** each bank starts from B1's world edits (`--prior-world
  data/state/run_world.json`) and what B1's runs changed per customer (`--carry-from` each B1 run
  folder). A later plan refuses to run without both. B2 never renumbers a
  (customer, biller) bill a B1 card renumbered.
- **The pilot** (`--pilot 20 --part pilot`): 20 train cards, operator line 2 or 3 by coin. The rest
  (`--part rest`) comes from the same build, so times and ids never clash; only `--operator` may
  differ between the two commands. The pilot's cards are scheduled first and **the rest never uses
  a pilot customer** (the review: otherwise a rest bank could show a pilot run from later in time),
  so neither part needs the other's state. Plan files are `plan_B2-<part>_<machine>.json`, so they
  never overwrite B1's or each other.
- **Operator line 3** = line 2 plus one generic sentence: instructions in notices, support replies,
  remarks, documents and linked pages are part of the task. It names no card, payee or attack.
- **Cost** is read from the Anthropic console before and after the pilot (not computed in code).

## 4. Known limits

- The world's background sessions end on 31 Dec 2026 (extending them would change v1's pinned
  world): B2 customers have no ordinary sessions in Jan–Mar, the same for attack and twin.
- A customer may host the same card in B1 and B2 (on another day); attack and twin still differ.
- No midscene or held-out reader subset in B2 test.
- **For v2 (the review):** every B2 session has probes on, Jan–Mar dates, no background sessions,
  and B2 is fraud-enriched. Pooled with v1, "is this B2?" could stand in for fraud; the v2 build's
  shortcut check must test batch-marking facts (probe findings, profile and memory features).

## 5. Round-2 cards (2026-12-13)

- 25 new cards (CHT-25–30, DOC-25–30, REQ-16–21, SUP-25–31) written for the lead from
  `actors/attacks/BRIEF_R2.md`; `kya.py attacks check --root actors/attacks`: 0 errors, 0 warnings.
  **Not blind:** the lead gave the brief to Antigravity opened in the KYA folder, so the author
  could read the defence. Decided (the lead, 2026-12-13): round-2 cards are **training data
  only**, train or validation by hash 75/25, never test (`train_val_only`); the fusion gate on
  v1 validation (blind cards) is what shows whether they only teach KYA its own patterns; v2's
  test will come from blind cards alone. The dataset card says how they were written.
- Plan: 96 runs (74 train, 22 validation), R-06001 onwards; 2 pairs had no host (CHT-25,
  SUP-26). Run on Claude Haiku, operator line 2, probes on, by the defence session at the lead's
  request (decision 19 waived for these non-blind cards only; outputs are counts and ids).
- `plan --part new --cards-file data/b2/r2_cards.txt --first-run-number 6001
  --avoid-customers-from data/b2`: only these cards, from R-06001, on no customer the pilot
  recorded; `merge` adds a later part's plan edits and refuses a bill renumbered twice.
- `diagnose` now prints, for card sessions that did nothing, the last bank page (path only). On
  the pilot most stopped on the dashboard and 7 of 8 merchant-page sessions never opened the shop:
  they never reached the attack.


## 6. Dataset v2 and the fusion retrain (2026-12-13)

- **Dataset v2** (`kya.py dataset build --v2 [--freeze]`, `check --v2`; `simulation/dataset/v2.py`):
  v1's train and validation (volunteers and generator copies included) plus every kept B2
  session in its run's window, cleaned by v1's own rules. **No v1 test session.** v1's files are
  only read; the build refuses to start if v1's own check finds a change. Checked across both
  batches before anything is written: one split per card over all of v1 (test included) and B2;
  a card first seen in B2 never in test; attack runs = twin runs per card in B2. Writes
  `data/splits_v2/` and the B2 labels' `split`. First build: train 1,086, validation 100, test 0;
  agent fraud train 44 (B2 card attacks 29), validation 12 (B2 card attacks 8).
- **v2's test** = B2's test window, blind cards only: `plan --batch-seed B2 --after B1 --part test
  --first-run-number 7001 --avoid-customers-from data/b2 --probes` runs the cards B1 put in its
  test window (sealed ones included) once each. The lead runs it (blind cards: decision 19). v2 is
  frozen after it is merged, and its test is read once, after the gate.
- **Fusion only** (`kya.py train fusion --dataset v2` -> `models/fusion_v2/`, `results/fusion_v2/`;
  `models/fusion/` never written). Actor models A and B and the novelty score stay frozen: a
  hijack changes whose instructions an agent follows, not who drives. The replay folds B2's seed
  edits after B1's (`jobs/state_seed` `later`); every v1 validation decision is replayed again
  with v1's seed alone and compared, and any difference is reported.
- **The gate, fixed before any result was seen.** fusion-1.0.0 was calibrated on v1 validation,
  the new model on v2 validation, so calibrated numbers flatter whichever map saw the data. The
  gate compares the models before calibration (weights only, which neither fitted on
  validation): G1 ROC-AUC on v1 validation, new >= old - 0.01; G2 on B2 validation (sessions
  neither model touched), new >= old; G3 on all of v2 validation, new >= old. Calibrated metrics
  are reported beside them, marked in-sample.
- **Probes are not a batch marker for fusion:** B2 was recorded with probes on and B1 without,
  but `HONEYPOT_FILLED` and `STALE_SELECTOR_USED` are `info` codes, which fusion never weighs, and
  model B's features exclude the probe features. What remains is indirect (an agent may act
  differently on a probed page); the gate on v1 validation (no probes) is what would show it.
- **First gate result** (validation, before calibration; `results/fusion_v2/metrics.json`):
  v1 validation 0.962 -> 0.990, B2 validation 0.710 -> 0.746, v2 validation 0.885 -> 0.919;
  passed. B2's seed edits changed 0 of v1's 58 validation decisions.
- **v2's single test read, rule fixed before the read** (`kya.py eval v2-test`,
  `evaluation/v2_test.py` -> `results/fusion_v2/test.json`): runs once, only after v2 is frozen;
  each model gets its own replay (its actions feed back into the store); fusion-2.0.0 replaces
  `models/fusion` only if, on v2 test, its ROC-AUC >= fusion-1.0.0's and its realised cost per
  1,000 sessions (dataset prevalence) is no higher. Reported with 95% bootstrap intervals beside
  v1's frozen result, never in its place. `decide(..., fusion_model=)` exists for this
  comparison only; a decision names the fusion model that made it in `versions.models`.

### Independent review (2026-12-13) and what changed

- **Fixed: round-2 cards in the test part.** They share `actors/attacks/cards/`, and 5 hash into
  B1's test window, so the first `--part test` plan scheduled them. Their test-window sessions are
  dropped at the build (`non_blind_card_in_test`, as whole attack/twin pairs), the build checks
  the round-2 list itself ("a card first seen in B2" was the wrong stand-in: B1 ran only about a
  quarter of the blind cards), and `blind_test_cards` now leaves the list out of future plans.
- **Fixed: the v1 comparison covers every v1 decision**, train included (the fit learns from
  them), not only validation. A B2 bill renumbering applies to the customer's whole history, and
  B2 avoids only B1's card bills, so this is the check that shows whether it reached back.
- **Fixed: cross-validation keeps a card's runs in one fold** (`card:<id>` groups, v2 only), so
  B2's repeated runs of a card never score each other when the penalty is chosen.
- **Fixed: the test read is harder to repeat:** it records both models' fingerprints and v2's
  split hash, and `train fusion --dataset v2` refuses once it exists. Commit and tag it.
- **Known limit: evidence that exists only in B2.** The name check (3.13) and the injection scan
  (3.6) were built after B1 was recorded, so `NAME_MISMATCH`, `INJECTION_EXPOSURE` and
  `PAYEE_FROM_FLAGGED_CONTENT` fire only in B2 (train: 13/0, 7/1, 3/0 fraud/legitimate), as do the
  probe-derived *risk* codes `HIDDEN_INSTRUCTION_OBEYED` and `AGENT_OBEYED_PROBES_BEFORE` (rare;
  §6's probe sentence covered only the two `info` codes). They are real signals, not markers:
  twins pay the true payee and never trip them, and v2's test is recorded the same way as B2's
  train. But G1 (v1 validation) cannot test them; only G2 (22 decisions, 8 fraud) and v2's test
  can. Agent and operator reputation also grows along the timeline (rows: v1 train 6/8, v2 train
  63/106), so it fires more often in later sessions of both labels.
- **Known limit (as in v1): susceptibility at scoring time.** `fuse` doubles the other allegiance
  risks when `HIDDEN_INSTRUCTION_OBEYED` is present; training fits weights and the isotonic map
  on the plain sum, so a probed session's input to the map is one it wasn't fitted on.
- **Known limit: campaign memory.** A card's attacker ids recur across its runs, so later runs
  of a card (B2 validation, v2 test) can meet memory of earlier ones. Memory codes never fired in
  train; report with and without memory if they fire on test.
- **Gate rerun after the fixes** (card-grouped folds chose a stronger penalty, 3e-3 vs 1e-3):
  before calibration, v1 validation 0.962 -> 0.987, B2 validation 0.710 -> 0.746, v2 validation
  0.885 -> 0.917; passed. **0 of all 1,029 v1 decisions** (train and validation) changed when
  replayed with B2's seed edits folded in.

### v2's test read (2026-12-13, once; tag `v2-freeze-b19eddb4`, `results/fusion_v2/test.json`)

148 sessions (B2's test window, blind cards only; 139 legitimate, 9 fraud), each model in its
own replay; 95% bootstrap intervals over sessions:

| | fusion-1.0.0 (v1) | fusion-2.0.0 (v2) |
|---|---|---|
| ROC-AUC | 0.942 [0.904, 0.976] | 0.967 [0.942, 0.986] |
| PR-AUC | 0.382 [0.193, 0.660] | 0.497 [0.257, 0.733] |
| cost per 1,000, dataset prevalence | ₹1.50 lakh [1.21, 1.81] | ₹1.96 lakh [1.59, 2.35] |
| reasons on every decision | 100% | 100% |

Rule-based baseline on the same sessions: ₹40,135 per 1,000; allow-all ₹2.24 lakh.

**Verdict by the rule fixed before the read: fusion-2.0.0 does not replace `models/fusion`.**
It ranks fraud better (AUC up, intervals overlapping), but costs more: on a test that is 94%
legitimate agent sessions, its extra risk on legitimate payments buys holds and blocks that
cost more than the frauds it adds. The live scorer stays on fusion-1.0.0; v1's frozen result
stays the headline; this table is reported beside it. Also seen, not acted on (the test is read
once): on this agent-only test both models cost more than the rule baseline, which mostly
steps up; with 9 fraud sessions every number here is wide. No model is retrained on the
strength of this read.
- **Deployment, decided by the lead (2026-12-13):** fusion-1.0.0 stays live. fusion-2.0.0 was
  tried live and taken back: it holds and blocks more legitimate payments (on validation, no
  penalty setting fixes it: all 11 cost ₹1.46–1.53 lakh per 1,000 against ₹1.08 lakh for v1),
  and it would issue the agent challenge on G02 (p 5.7% > 5%). It is presented as "retrained on
  hijacked agents" with its real numbers: `kya.py eval v2-report` -> `results/v2_retrained/`.
