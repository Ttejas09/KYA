# performance "How did it perform": every measured number, and what isn't measured yet

Facts only, no prose. Every number and claim carries its source. "not computed" where none exists.

- **Status:** cross-step material, not a PLAN step. The step that produces the reported metrics is PLAN 4.6 "Required metrics" ([ ], docs/PLAN.md line 721 at HEAD), after 4.5 "Freeze and the single test run" ([ ], HEAD line 717).
- **Built by:** the lead (every results file below was written by the lead's commands: `0564db3`, `0fda394`, `6255b2b`).
- **Pulled forward:** no.
- **Design pages:**
  - p.26: "All required metrics are reported on the held-out test set, touched once, with 95% bootstrap intervals. Every threshold, calibration and design choice is fixed on validation first."
  - p.27 (metric table): "Macro-F1 and per-class recall (human, scripted bot, LLM agent) | Full test; hard mode separately, per mimicry level"; "ROC-AUC and PR-AUC, malicious vs legitimate | Full test; unseen framework and unseen attack styles separately"; "Expected cost per 1,000 sessions | Our system vs allow-all vs the rule-based policy; at dataset prevalence and reweighted to an assumed real-world prevalence"; "p50 and p95 scoring latency (p99 too) | Full test, on the named laptop CPU"; "Reason-code coverage | All decisions (target and test: 100%)". Robustness studies on p.27: mimicry dial, ablation ladder, leave-one-framework-out matrix, schema stress, cost sensitivity, fairness slice, red-team round.
  - p.21: "target of p95 at or under 30 ms. That leaves more than threefold headroom under the 100 ms budget." and "report p50, p95 and p99 plus latency against log length."
  - p.8: "Synthetic data so easy that every metric is near 1.0, or any leakage of the test set into tuning." (what not to do)
- **Brief pages:** p.6 "Success Metrics: Macro-F1 and per-class recall across human / scripted bot / LLM agent, with hard-mode reported separately; ROC-AUC and PR-AUC for separating malicious from legitimate sessions, including on the unseen agent or attack configuration; Expected cost per 1,000 sessions under the cost matrix, against an allow-all baseline and a simple rule-based policy; p50 and p95 scoring latency against the 100 ms budget; Share of decisions with reason codes (target 100%)". p.7 "Honest evaluation: report all results on a held-out test set never used for training or tuning, and compare against at least one simple baseline."

**Headline for the book:** no test-split number exists yet (invariant 6; PLAN 4.5 not done). `p_fraud` is 0.5 on every decision until fusion (2.12) exists, so no malicious-vs-legitimate AUC, cost, or action-quality number can be computed yet. What exists: the dataset's composition, the generator's realism, shortcut checks, actor model A on validation and leave-one-framework-out (train + validation), latency on this laptop, and checks on the goldens.

## 1. Sources read
- `results/actor_a/metrics.json`, `results/latency/latency.json` (both the committed HEAD version and the working-tree version changed 2026-12-12 01:06), `results/realism/realism.json`
- `data/splits/SPLITS.json`, `data/splits/SHORTCUTS.json`, `data/DATASET_CARD.md`, `data/generated/GENERATED.json`
- `models/actor_a/model.json`, `models/actor_a/MODEL_CARD.md`
- `docs/decisions/actor-model-a.md`, `docs/decisions/dataset-v1.md`, `docs/decisions/authenticity-lane.md` (untracked, uncommitted)
- `docs/PLAN.md` (HEAD) 2.12–2.15, 3.2, 3.3, 3.18, 4.1–4.10, 5.4; `docs/CONTEXT.md` lines 56–57, 77, 91, 103–111, 184, 426; `docs/LEARNING_LOG.md` lines 740, 762–763
- `evaluation/latency/__main__.py` lines 3, 19–21; `kya.py` lines 53–56
- design p.8, p.21, p.26, p.27; brief p.6, p.7 (extracted text)

## 2. Commits (oldest first; from `git log` and `git show --stat`)
| commit | subject | main files |
|---|---|---|
| `6255b2b` | Step 2.14 closed: … first result on the i7-13620H | `results/latency/latency.json` (first version) |
| `0fda394` (2026-12-11 22:36) | Step 2.15 closed: … the split frozen | `results/realism/realism.json`, `data/splits/SHORTCUTS.json`, `SPLITS.json`, `data/DATASET_CARD.md` |
| `0564db3` (22:36) | Step 2.8: actor model A … | `results/actor_a/metrics.json` (+359), `results/latency/latency.json` (rerun), `models/actor_a/*` |
| working tree (2026-12-12 01:06, uncommitted) | latency rerun (by the main session or the lead; not by this researcher) | `results/latency/latency.json` (`git status`: ` M`) |

## 3. Files and functions
| file | its job | top-level keys (in file order) |
|---|---|---|
| `results/actor_a/metrics.json` | actor model A: training, chosen settings, validation, leave-one-framework-out, grid | `model_version`, `data_digest`, `train`, `chosen_settings`, `temperature`, `validation_before_calibration`, `validation`, `leave_one_framework_out`, `top_features_by_gain`, `grid`, `versions` |
| `results/latency/latency.json` | scorer latency on this laptop (2.14) | `machine`, `visits`, `repeat`, `decisions_timed`, `seed_load_s`, `skipped`, `total_ms`, `target_p95_ms`, `limit_ms`, `meets_target`, `steps`, `allegiance_and_context_lanes`, `input_setup`, `input_hash`, `by_length`, `padded` |
| `results/realism/realism.json` | the generator's realism check (3.20) | `auc`, `max_auc`, `passed`, `auc_by_class`, `real`, `generated`, `folds`, `seed`, `top_features_by_gain` |
| `data/splits/SPLITS.json` | split counts and hashes (2.15) | `manifest_sha256`, `dataset_version`, `frozen`, `volunteer_seed`, `counts`, `generated`, `excluded`, `folds`, `membership`, `files` |
| `data/splits/SHORTCUTS.json` | shortcut checks (2.15) | `sessions`, `flag_auc`, `purity`, `min_each_side`, `checks`, `mule_account_age`, `device_hashes`, `not_measurable` |
| `data/generated/GENERATED.json` (git-ignored) | what the generator made | `generator_version`, `seed`, `parents`, `copies`, `by_class`, `copies_without_room`, `units_not_copied`, `pace_pools` |
| `models/actor_a/model.json` | model A's settings and hashes | `model_version`, `classes`, `features`, `temperature`, `settings`, `data_digest`, `model_sha256` |
| `evaluation/latency/__main__.py` | which logs latency times | `default_logs` line 19: goldens + every `data/raw/*.jsonl` (line 21) |
| `kya.py` | `eval` is a placeholder | `NOT_BUILT_YET = {"eval": "4.6", "demo": "5.2"}` lines 53–56 |

## 4. Libraries and tools
| library | what it is | why chosen / what was rejected (source) | licence (source) | pyproject extra | import line as written (path:line) | the 1–2 functions we use |
|---|---|---|---|---|---|---|
| LightGBM 4.7.0, scikit-learn 1.10.0, numpy 2.5.5 | produced metrics.json and realism.json | design reuse list (AGENTS.md §8) | MIT / BSD-3 / BSD-3 (`docs/decisions/licences.md`:62, 64, 75) | `models` | `from lightgbm import LGBMClassifier` training/realism.py:26 | `roc_auc_score`, `StratifiedGroupKFold` (realism.py:27–28) |
| (none yet) bootstrap, MAPIE, interpret/EBM | needed for 4.6 intervals, 3.3 novelty, 3.18 fusion v2 | AGENTS.md §8 lists mapie, interpret | — | not installed (no extra holds them; pyproject.toml lines 35–41 list numpy, scikit-learn, lightgbm only) | — | — |

## 5. Contract versions this step introduced or changed
- none. `contracts/DECISION.md` defines the output that 4.6 will score; contract now 1.16.0 (`contracts/CHANGELOG.md` line 5, committed `e84ea03`/`b1a2f6e`).

## 6. Decisions

### Dperf-1: Model A's selection rule and its honesty caveat
- **Kind:** we decided (builder's choice the lead can change; `docs/decisions/actor-model-a.md` lines 6–8, §2 lines 35–45; CONTEXT §3 item 23)
- **Options:** best in-distribution CV loss; best unseen-framework recall; a mix.
- **Choice:** keep settings within 0.05 of the best grouped CV log loss; among them, those within 0.02 of the best mean leave-one-framework-out recall are ties; the tie with the best CV loss wins → 4 leaves, min leaf 20, column share 0.15, 500 trees (a = 0.073, b = 0.66).
- **Why:** the first rule (single best b) picked column share 0.8 by 0.008, which leaned on the automation flag and named golden G10 an agent (actor-model-a.md:40–44).
- **What it means for performance:** "Validation took part in choosing the settings, through (b), so its 78/78 isn't an untouched estimate; the test split (PLAN 4.5) is" (actor-model-a.md:68–69).

### Dperf-2: Report on test once; tune only on validation
- **Kind:** design says (p.26) + invariant 6 (AGENTS.md §6)
- **Choice:** no metric on test until 4.5; training never returns test unless named (training/dataset.py:15–17).
- **What would have broken:** "Results discounted" (design p.31 risk row "Test leakage through memory or tuning").

### Dperf-3: Cost reweighting prevalence
- **Kind:** the lead chose (CONTEXT §3 item 4, line 184): 0.00068% = 12.64 lakh UPI fraud incidents ÷ ~18,586 crore UPI transactions (FY2024-25), plus prior-shift correction, a sweep across fraud rates, and the break-even point.
- **Status:** not computed (needs fusion and 4.6). A non-UPI fraud rate is "offered, not yet decided" (CONTEXT:454).

### Dperf-4: The "fake some things" request
- **Kind:** the lead asked; the builder declined (CONTEXT line 110; §3 item 23): "every number is computed, nothing tuned on test or the goldens".

## 7. Numbers

### 7a. Dataset (2.15, 3.20)
| number | what it means | source |
|---|---|---|
| 545 recorded, 30 dropped, 515 kept | real sessions | dataset-v1.md:61–62; SPLITS.json `excluded` (7 + 23) |
| 300 / 78 / 137 | kept real per split | SPLITS.json `counts.{train,validation,test}` |
| 85 / 248 / 165 / 17 | people / bots (all fraud) / agents legitimate / agents fraud, all splits | DATASET_CARD.md:25 |
| 5 / 4 / 8 | agent fraud per split | SPLITS.json `counts.<split>."llm_agent fraud"` |
| 633 copies (97 / 350 / 176 / 10) of 298 parents, 13 without room | fitted generator | `data/generated/GENERATED.json` `copies`, `by_class`, `parents`, `copies_without_room` |
| 1,148 | labelled sessions | DATASET_CARD.md:28 |
| 15 / 1 | screenshot sessions (test) / completed | DATASET_CARD.md:43, 151 |
| 39 (14 screenshot) | agent sessions that didn't complete their task | DATASET_CARD.md:45–46 |

### 7b. Generator realism (3.20)
| number | what it means | source |
|---|---|---|
| 0.5459 | real-vs-copy AUC, overall (limit 0.6, passed true) | `results/realism/realism.json` `auc`, `max_auc`, `passed` |
| 0.5318 / 0.5473 / 0.5574 | per class human / scripted_bot / llm_agent | `auc_by_class.*` |
| 300 vs 633, 5 folds, seed 20261211 | sizes and settings | `real`, `generated`, `folds`, `seed` |
| 0.518 … 0.752 | the 13 generator variants tried | `docs/decisions/dataset-v1.md`:146–160 (markdown only) |

### 7c. Shortcut checks (real train + validation, 378 sessions)
| number | what it means | source |
|---|---|---|
| none flagged; strongest 0.821 (`token manual`) | agent fraud (9) vs legitimate agents (89) | SHORTCUTS.json `checks[0]` |
| 4 flagged (`content_support_chat`, `token add`, `token note`, `token support`); strongest 0.688 | card runs (40) vs other agent runs (58) | `checks[1]` |
| marker `two_sessions_in_run` 0.712 (report only) | all fraud (221) vs all legitimate (157) | `checks[2]` |
| 0.735, not flagged | mule account age, 36 mule vs 116 legitimate payments | `mule_account_age.auc_younger_is_mule` |
| 4 / 1 / 5, 1 shared | device hashes by class | `device_hashes` |

### 7d. Actor model A (2.8): train + validation only
| number | what it means | source |
|---|---|---|
| 933 sessions (300 real + 633 copies), 951 decisions; by class llm_agent 260, scripted_bot 525, human 148 | training data | metrics.json `train.*` |
| 78 / 78 | validation sessions classified right (17 human, 37 bot, 24 agent) | `validation.confusion_matrix.counts` (diagonal 17, 37, 24; all off-diagonal 0) |
| 1.0 / 1.0 / 1.0, macro F1 1.0 | validation recall per class | `validation.recall.*`, `validation.macro_f1` |
| 0.003 / 0.003 | validation log loss per decision / calibration error (before and after T) | `validation.log_loss_per_decision`, `validation.calibration_error`, `validation_before_calibration.*` |
| 1.0 | temperature (bounded [1, 8]; unbounded went to 0.24) | `temperature`; actor-model-a.md:53–55 |
| 0.0196 (51 sessions; predicted human 44, llm_agent 1, scripted_bot 6) | recall with browser-use left out | `leave_one_framework_out.browser-use.*` |
| 0.6933 (75; human 5, llm_agent 18, scripted_bot 52) | httpx left out | `leave_one_framework_out.httpx.*` |
| 0.9559 (68; llm_agent 3, scripted_bot 65) | playwright left out | `leave_one_framework_out.playwright.*` |
| 0.7021 (47; human 9, llm_agent 33, scripted_bot 5) | playwright-mcp-loop left out | `leave_one_framework_out.playwright-mcp-loop.*` |
| 0.9275 (69; llm_agent 5, scripted_bot 64) | selenium left out | `leave_one_framework_out.selenium.*` |
| 24 settings; chosen cv_log_loss 0.0727, unseen_framework_recall 0.6597 | the grid and the chosen point (`grid[1]`) | `grid[*]`, `chosen_settings` |
| api_calls_per_min, short_gap_share, gap_median_ms, gap_entropy_bits, think_before_click_share, keystroke_gap_cv, automation_flag (7th), … | top 12 features by gain | `top_features_by_gain` |
| 11 / 11 | goldens named as their scripts say | actor-model-a.md:65 (a regression test, `engine/tests/test_goldens.py`) |

### 7e. Latency (2.14 harness; this laptop: i7-13620H, Python 3.13.17, Windows 11 build 26300)
Two versions exist. **Committed** (`git show HEAD:results/latency/latency.json`, from `0564db3`, 2026-12-11 22:36) and **working tree** (changed 2026-12-12 01:06, uncommitted). Both: 556 visits × 50 repeats = 27,800 decisions; target p95 30 ms; limit 100 ms; `meets_target` true.

| key | committed (HEAD) | working tree (01:06) |
|---|---|---|
| `seed_load_s` | 1.49 | 1.52 |
| `total_ms` p50 / p95 / p99 / max | 1.59 / 4.439 / 5.598 / 8.647 | 1.79 / 5.083 / 6.585 / **97.111** |
| `steps[0]` Parse and validate (target "a few ms") p50 / p95 | 0.229 / 1.028 | 0.236 / 1.067 |
| `steps[1]` One feature pass ("a few ms") | 0.253 / 0.642 | 0.266 / 0.675 |
| `steps[2]` Mandate rules and Ed25519 ("under 1 ms"), `within` false | 0.005 / 1.514 | 0.011 / 1.673 |
| `steps[3]` State-store lookups ("under 1 ms") | 0.086 / 0.144 | 0.089 / 0.154 |
| `steps[4]` Goal estimate and change-point ("about 1 ms") | "not built" | "not built" |
| `steps[5]` Two GBMs plus fusion ("1-3 ms"), note "model A only" | 0.642 / 0.811 | 0.708 / 1.083 |
| `steps[6]` Decision and reason text ("under 1 ms") | 0.069 / 0.2 | 0.074 / 0.333 |
| `allegiance_and_context_lanes` p95 | 0.151 | 0.163 |
| `input_setup` p95 | 0.146 | 0.178 |
| `input_hash` p95 | 1.159 | 1.194 |
| `by_length` 0–49 / 50–99 / 100–199 / 200–399 / 400–999 events, p95 | 2.576 / 1.938 / 4.516 / 5.125 / 6.348 | 3.035 / 2.606 / 5.263 / 5.866 / 6.884 |
| `by_length` decisions per bucket | 12,650 / 5,350 / 6,050 / 2,750 / 1,000 | same |
| `padded` G04 → 1,000 events (1,015 sent) p50 / p95 | 11.468 / 11.701 | 11.437 / 11.729 |
| `padded` G04 → 3,000 (2,515 sent) | 23.242 / 24.18 | 23.768 / 24.515 |
| `padded` G04 → 10,000 (3,000 sent) | 31.051 / 32.934 | 28.946 / 30.809 |
| `padded` G04 → 30,000 (3,000 sent), max | 30.906 / 36.413, max 39.991 | 30.908 / 33.134, max 33.141 |

Earlier runs (docs only): 2.14's first run, 79 visits × 50: p50 1.06, p95 1.99, p99 2.39, max 4.26 ms; G04 padded to 10,000/30,000 events about 13 ms (PLAN HEAD line 525; CONTEXT:91). Scoring core before training: "p95 0.18 ms in-process" (CONTEXT:77).

### 7f. Other measured facts in the docs
| number | what it means | source |
|---|---|---|
| G04, G07 block on rule floors; G08, G11 block after model A; all 11 goldens pass `decision_problems()` | golden decisions | PLAN HEAD 2.13 lines 511–512; actor-model-a.md:89–90; CONTEXT:107 |
| blocks G04; allows G01, G08; steps up the rest | the frozen rule baseline on the goldens | CONTEXT:57 |
| 55 human payments: no floor; 36 unsigned agent payments and 35 bot payments with no mandate: step-up; 43 signed agents unchanged; 0 unsigned requests with a mandate; 0 mixed verdicts | authenticity lane (2.11, in progress) on train + validation, 378 visits | `docs/decisions/authenticity-lane.md`:24–35 (**untracked, uncommitted**); PLAN working tree 2.11 line |
| 0 of 32 attack runs hijacked (operator v1); 3 of 5 on a made-up attack (v2) | agent gullibility check, outside the dataset | LEARNING_LOG:762–763 |
| 23 of 71 agent runs not completed; 538 of 594 page-code steps rejected | the adapter bug | LEARNING_LOG:740 |
| 335 recorded visits replayed through `/score` and `/observe`, no error | whole-repo check, before the split | CONTEXT:426 |
| ₹48,000 mule forward blocked by a live service | first live check | CONTEXT:77 |

## 8. Code excerpts worth showing (each at most ~25 lines)
### Which logs the latency harness times
- **Where:** `evaluation/latency/__main__.py:19-21` at HEAD
- **Anchor:** `def default_logs() -> list[Path]:`
- **What it shows:** goldens plus every recorded log in `data/raw/` (so the 556 visits include test-split logs; timings only).
### `eval` is a placeholder
- **Where:** `kya.py:53-56`
- **Anchor:** `NOT_BUILT_YET = {`
- **What it shows:** `"eval": "4.6"`, `"demo": "5.2"`: `python kya.py eval` prints that it is built in PLAN step 4.6.

## 9. Tests
- `evaluation/tests/test_latency.py` (every run; budget checks), `training/tests/test_training.py` (calibration may soften, never sharpen, line 130; test sessions never returned, line 81), `engine/tests/test_goldens.py` (goldens named right).
- Known flake: `evaluation/tests/test_latency.py::test_a_huge_visit_is_cut_to_the_input_bound` failed once under memory pressure (worst padded sample over 100 ms; passes alone); "Changing it to the median was refused as weakening a failing test" (CONTEXT:121, "Next for the lead" item 0).
- No test asserts a metric value on validation or test.
- Command run: none for this file.

## 10. Try it
- `python kya.py latency [logs] [--repeat 50]` (kya.py:356–358) — **never run** by researchers (rewrites `results/latency/latency.json`; read the file instead).
- `python kya.py train actor-a` (training/__main__.py:26) — never run.
- `python kya.py eval` (kya.py:53–56) — exists only as a "built in PLAN step 4.6" placeholder.
- `python kya.py baseline <golden log files>` — safe; not run for this file (see 1.11 notes).

## 11. What went wrong
| problem | how it was found | fix (commit) | the rule we keep now | source |
|---|---|---|---|---|
| Model A leaned on the automation flag and named golden G10 an agent | the goldens (hand-written naive bot) | tie step in the selection rule; retrained (`0564db3`) | a near-tie on noisy fold recalls isn't a reason to pick | actor-model-a.md:40–45; LEARNING_LOG:826, 828 |
| Calibrating on an all-correct validation split pushed T to 0.24 (over-certain) | while calibrating | T bounded to [1, 8] | calibration may soften, never sharpen | actor-model-a.md:53–55; LEARNING_LOG:827 |
| Pooled realism gate let bots through at 0.608 | second review | gate per class | gate on every class you report | dataset-v1.md:197–198 |
| A latency budget test failed under memory pressure | full-suite run | none (weakening refused; the lead's call) | never weaken a failing test | CONTEXT:121 |

## 12. Lessons (LEARNING_LOG / CONTEXT §7, with line numbers)
- LEARNING_LOG:825 "a pooled score hides a failing class".
- LEARNING_LOG:826 "a 'near-perfect' metric from one framework says little; leave-one-framework-out is the honest test, and its fold recalls (0.02 to 1.0) are too noisy to break a 0.008 tie".
- LEARNING_LOG:827 bound calibration so it can only soften.
- LEARNING_LOG:828 a hand-written golden caught what the recordings couldn't (every recorded bot ran in stealth mode).
- CONTEXT §7 "Never invent numbers or citations".

## 13. Status honesty: what is not built, or in progress
**Not measured yet, with the PLAN step that will measure it (HEAD line numbers):**

| wanted (design p.26–27 / brief p.6) | status | PLAN step (HEAD line) |
|---|---|---|
| Macro-F1 and per-class recall on the full test split | not computed | 4.6 (721), after 4.5 (717) |
| Hard mode per mimicry level | not computed; every session is mimicry level 0 (DATASET_CARD.md:45) | 4.1 (695), 4.6 |
| ROC-AUC and PR-AUC, malicious vs legitimate: full test, unseen framework, unseen styles | not computed; needs fusion (`p_fraud` is 0.5 now) | 2.12 (505), 4.6 |
| Expected cost per 1,000 vs allow-all vs the rule baseline, at dataset prevalence and reweighted (0.00068%) | not computed | 4.6; baseline rules in 4.6 bullet "From 1.11" |
| p50/p95/p99 latency "Full test, on the named laptop CPU" | only the 2.14 harness numbers above (goldens + all recorded logs) | 4.6, 4.10 (751) |
| Reason-code coverage on all decisions | not computed on the dataset; goldens pass `decision_problems()`; "A test asserting 100% catalogue coverage" still listed | 2.13 (510, bullet line 518), 4.6 |
| 95% bootstrap intervals | not computed | 4.6 |
| Mimicry dial, ablation ladder, LOFO matrix across all frameworks (only model A's 5-fold recalls exist), schema stress (incl. how often `to_base()` loses the automation flag), cost sensitivity, fairness slice | not computed | 4.7 (730) |
| Red-team before/after | not computed | 4.3 (708) |
| Campaign immunity | not computed | 4.8 (743) |
| Decision map, hijack replay, latency histogram | not made | 4.9 (746) |
| Novelty score (conformal, MAPIE) | not built; browser-use left out scores 0.02, the novelty floor's case | 3.3 (567) |
| Model B (extended features) | not built | 3.2 (563) |
| Fusion v1 / v2, isotonic calibration, reliability plots | not built | 2.12 (505), 3.18 (666) |
| Gate 1: the full pipeline on the validation split | not reached | PLAN HEAD line 550 |
| Results with and without generator copies; with and without content evidence (card-run markers); by operator version | promised, not computed | dataset-v1.md:81, 179; DATASET_CARD.md:65, 154 |
| The results table | not written | 5.4 (774) |

## 14. Book material ideas
- **Diagrams:** a "what exists vs what's coming" board (left: dataset, realism, shortcuts, model A validation/LOFO, latency; right: the p.27 metric table, each with its PLAN step); a pipeline timeline from 2.15 freeze → 2.12 fusion → 3.x → 4.5 single test run → 4.6/4.7.
- **Toy example idea** (not our code): the AUC toy in 3.20.md §14 (`C:\Users\tejas\AppData\Local\Temp\claude\s\298220066334\scratchpad\research\R2-G\toys\toy_auc.py`, output 0.502 / 0.769) also explains ROC-AUC for the future malicious-vs-legitimate metric.
- **Real example from our repo:** metrics.json `leave_one_framework_out.browser-use`: 51 sessions, recall 0.0196, predicted human 44 → the case the novelty score exists for (actor-model-a.md:71–75).
- **Judge asks:**
  1. "What's your accuracy on the test set?" → Not run yet, by design: the test split is touched once after the freeze (PLAN 4.5); no test number exists (invariant 6).
  2. "100% on validation, isn't that too good?" → Validation holds only frameworks seen in training and took part in choosing settings; on frameworks never seen, recall is 0.96 / 0.93 / 0.70 / 0.69 / 0.02 (actor-model-a.md:104–109; metrics.json).
  3. "How fast is it?" → On this laptop, p95 4.4 ms over 556 visits (committed); the mandate-rules row misses its "under 1 ms" target at p95 1.5 ms; padded 10,000–30,000-event visits 31–40 ms degrade the actor lane to a step-up (latency.json HEAD; actor-model-a.md:95–98). A later uncommitted rerun shows p95 5.1 ms and one 97 ms sample.
  4. "What does fraud detection score today?" → Nothing yet: `p_fraud` is 0.5 until fusion; every decision is at least a step-up (degraded floor) (authenticity-lane.md:35, uncommitted).
  5. "Does the generator inflate your numbers?" → Copies are train only; every validation number above is on real sessions; realism AUC 0.546.
- **Check yourself:**
  1. Which split may report the required metrics? → Test only, once, after the freeze.
  2. Why is `p_fraud` 0.5 today? → Fusion (2.12) isn't built; the decision layer uses 0.5 and the degraded floor.
  3. Which left-out framework does model A miss, and what catches it? → browser-use (0.02); the novelty score (3.3).
- **Rebuild checklist outline:** n/a (no code in this file); for 4.6: freeze (4.5) → score test once with memory replayed in time order → metrics with bootstrap → cost per 1,000 with the frozen baseline.
- **Screenshots needed:** none (no run allowed); optionally render `results/realism/realism.json` and the model card's LOFO table.
- **Chart data files:**
  - split counts: `data/splits/SPLITS.json` → `counts.{train,validation,test}.{"human legitimate","scripted_bot fraud","llm_agent legitimate","llm_agent fraud"}`, plus `generated.*` for train copies;
  - realism AUC per class: `results/realism/realism.json` → `auc`, `auc_by_class.{human,scripted_bot,llm_agent}`, reference line `max_auc`;
  - generator variants: `docs/decisions/dataset-v1.md`:146–160 (markdown table, no JSON);
  - left-out recall: `results/actor_a/metrics.json` → `leave_one_framework_out.<framework>.recall` (and `.predicted.*` for stacked bars, `.sessions`);
  - validation confusion matrix: `validation.confusion_matrix.{rows_true_cols_predicted,counts}`;
  - settings grid scatter: `grid[*].cv_log_loss` vs `grid[*].unseen_framework_recall`, chosen = `chosen_settings` (`grid[1]`);
  - latency percentiles: `results/latency/latency.json` → `total_ms.{p50,p95,p99,max}`, `steps[*].{step,target,p50_ms,p95_ms,within}`, `by_length[*].{events,decisions,p50,p95,p99,max}`, `padded[*].{visit,events_sent,p50,p95,p99,max}`; say which version (HEAD or working tree);
  - shortcut AUCs: `data/splits/SHORTCUTS.json` → `checks[*].strongest`.
  - Latency **histogram** (design p.28 show piece): per-decision timings are not stored (only percentiles) — not computed.
- **Estimated pages for this chapter:** 5–7.

## 15. Not computed (wanted, but no source exists)
- Every test-split metric (macro-F1, per-class recall, ROC-AUC, PR-AUC, cost per 1,000, test latency, reason-code coverage, bootstrap intervals).
- Any fraud-detection metric on validation (needs fusion).
- Per-decision latency samples for a histogram.
- Results with and without copies / content evidence / per operator version.
- Model B, novelty, fusion, goal drift, change-point timings (`steps[4]` "not built").

## 16. Looks wrong in the repo (report only, never fix)
- **Latency file changed after the docs:** `results/latency/latency.json` in the working tree (2026-12-12 01:06, uncommitted) shows p95 5.083 ms and **max 97.111 ms** (bucket 100–199 events), close to the 100 ms limit; CONTEXT:108 and PLAN HEAD line 527 quote the committed p95 4.44 / max 8.65. Possibly machine load from parallel sessions (reasoning, not checked). Worth a look before any number goes in a book.
- **Latency timed test-split logs:** the harness times every `data/raw/*.jsonl` (evaluation/latency/__main__.py:3, 21), so the 556 visits include the 137 test sessions' logs before PLAN 4.5. Only timings are recorded, no decision quality; whether that counts as "touching" test under invariant 6 is the lead's call.
- **Stale realism numbers** in `models/actor_a/MODEL_CARD.md`:81 / `training/actor_model.py`:456 ("realism AUC 0.572, bots 0.608"; now 0.546 / 0.547).
- **Mandate-rules row** `within: false` (1.514 ms committed, 1.673 ms working tree vs "under 1 ms"): known and recorded (actor-model-a.md:97–98; CONTEXT:108), not fixed.
