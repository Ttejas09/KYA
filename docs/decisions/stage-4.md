# Stage 4: evaluation machinery, and the check of 4.1 and 4.2

**Date:** 2026-12-12 · **Spec:** design p.13–14, p.19, p.26–28 · **PLAN:** 4.1, 4.2, 4.6–4.10

## 1. What was built

- `python kya.py eval [--split validation] [--bootstrap N] [--no-campaign]`
  (`evaluation/__main__.py`). It replays train and validation in time order on one store, using
  the same lanes, the same `jobs/` updaters and the same `training/replay.py` timeline as fusion
  training (`evaluation/replay_eval.py`). It decides every payment and visit, then:
  - writes `results/evaluation/<split>/metrics.json` and `REPORT.md` (`evaluation/metrics.py`);
  - draws the show pieces (`evaluation/show_pieces.py`): the decision map, the G03 hijack
    replay, and the latency histogram.
- `python kya.py eval freeze` refuses a dirty `engine/ common/ jobs/ models/ contracts/`. It
  writes `evaluation/FREEZE.json` (commit, model, split and catalogue hashes) and adds the tag
  `results-freeze-<sha8>`. Only then does `--split test` open (PLAN 4.5, invariant 6). A test
  checks the refusal.
- **One session is one unit.** Its strictest decision speaks for it (ties go to the higher
  p_fraud). Generated copies are never scored. Bootstrap intervals use 95% of sessions,
  seed 2026.

## 2. Choices (builder's; the lead may overrule)

1. **`evaluation/` may import `training/`, one way only.** This reuses the dataset loader and the
   exact replay, so evaluation can't drift from how fusion was trained. It is in the boundary
   table and `tests/test_import_boundaries.py`.
2. **Costs are realised.** A fraud session loses its action's share of the exposure (allow 1,
   step-up 0.3, hold 0.1, block 0). A legitimate session pays the action's fixed cost. Re-weighted
   prevalences mix the fraud and legitimate means; the real rate is 0.00068%.
3. **Challenge-cost sensitivity** (design p.6) is a labelled variant only: ₹0, 5, 10 and 20
   (the default) for an agent-challenge step-up. The headline numbers always use ₹20.
4. **Campaign immunity** (4.8) runs a second replay in which a session's payees are hot-listed
   24 hours after a fraud session ends (item 12, `common/state_items.HOT_LISTED`). The engine
   cites `PAYEE_ON_HOT_LIST`, but fusion gives it 0 weight (it never fires in training), so the
   study prices a separate "KYA + hot-list block" policy. None of this enters the headline
   numbers.
5. **Schema stress on base logs.** `to_base()` keeps page views but drops their details. The
   allegiance lane used to crash on them, which degraded every decision (AUC 0.48). That is
   fixed (`engine/lanes.py`). Base logs also lose the mandate's `principal_id` context, so
   mandate checks fail closed (`MANDATE_SIGNATURE_INVALID`). That is the intended fail-safe, and
   we report it as a finding rather than work around it.
6. **`STAKE_BLIND_TIMING`** (design p.13, actor lane, info, 0 points): the item fires when a
   payment of ₹10,000 or more (the RBI threshold, B18) was confirmed no slower than the median
   ordinary page of the visit. It needs at least two ordinary pages to compare against.

## 3. The check of Antigravity's 4.1 and 4.2

- **Correct as built:**
  - levels 0–3, with level 3 in test only, and attack and twin sharing a level;
  - httpx refuses levels above 0;
  - labels carry the level;
  - probes are gated by `probes_enabled=False` and `KYA_PROBES=1`, so default pages are
    unchanged and `test_ui_contract.py` passes;
  - probe events use the bank's simulated clock;
  - the honeypot never logs its value;
  - `HIDDEN_INSTRUCTION_OBEYED` (wired in Stage 3) reads the bank's `hidden_instruction` /
    `followed` event as the bank writes it.
- **Fixed:**
  - `mimicry_for` drew from the plan's own Random, so every later choice moved and
    `kya.py plan --batch-seed B1` no longer gave the plan the frozen dataset was recorded from.
    Hard mode is now `kya.py plan --hard-mode`, drawing from its own Random
    (`<seed>:mimicry`); a test checks that a hard-mode plan differs only in levels;
  - the coverage test's waiting list was out of date (`HONEYPOT_FILLED` and
    `STALE_SELECTOR_USED` are wired);
  - `STAKE_BLIND_TIMING` was built.
- **Known limits:**
  - no hard-mode or probe batch has been recorded. The mimicry dial shows level 0 only, and the
    probe codes weigh 0 in fusion until a recorded batch and a retrain;
  - the manual screen-reader pass (NVDA or VoiceOver) is still open.

## 4. Validation results (`kya.py eval --bootstrap 200`, 78 sessions, 41 fraud)

| Result | Value |
|---|---|
| Macro-F1 | 1.0 |
| ROC-AUC | 0.980 [0.939, 0.999] |
| PR-AUC | 0.977 |
| Cost per 1,000: KYA | ₹2.48M |
| Cost per 1,000: rule baseline | ₹38.4M |
| Cost per 1,000: allow-all | ₹69.0M |
| Reason coverage | 100% |

- **Base-only logs:** AUC 0.65. The automation flag is lost in 21 of the 78 sessions.
- **Campaign:** 8 fraud sessions and 0 legitimate ones hit the hot list. All 8 were already
  blocked, so validation shows no added saving.
- These are development numbers. The test numbers come from the single run after the freeze.

## 5. Closing Stage 4 (the lead: hard mode isn't required; "do what is recommended")

- **Hard mode (4.1): a stretch goal, not run.** The brief lists "hard-mode results for agents
  that mimic human behaviour" under Stretch Goals (p.6), not Minimum Viable. The code stays
  (`kya.py plan --hard-mode`, mimicry levels 1–3). Every recorded session is level 0, and the
  report says so beside the mimicry dial.
- **Red-team round (4.3): not run.** It needs the blind author's separate, locked session, and
  the brief doesn't ask for it. The held-out attacks it would add already exist: the blind
  author's sealed test-only cards (the encoded-text and sleeper styles) are scored once, in the
  test run.
- **Slow lane (4.4): not built.** The design marks it optional. It would put an LLM next to
  decisions, against a ₹0 budget, and it stays off in every evaluation anyway.
- **Screen-reader pass (4.2):** probes are off by default and were off in every recorded
  session, so no person has met one. The automated Chromium accessibility-tree check passes.
  The manual NVDA/VoiceOver pass is a known limit for anyone who turns probes on.
- **D4 kept (option a):** a small legitimate payment steps up at the dataset's prevalence,
  because 58 fused validation decisions can't support more certainty. The cost sweep reports
  the real prevalence alongside.
- **4.5:** the freeze, then the single test run, which also reports `grid_click_alignment()`
  for the screenshot agents (`grid_alignment` in `metrics.json`).

## 6. The single test run (PLAN 4.5; frozen at `faca1c00`, tag `results-freeze-faca1c00`)

`kya.py eval --split test --bootstrap 1000` scored 137 sessions (44 fraud, 93 legitimate),
replaying train, validation and test in time order. Full output is in
`results/evaluation/test/`.

| Metric | Value [95% interval] |
|---|---|
| Macro-F1 | 0.987 [0.965, 1] |
| Recall: human | 1.0 |
| Recall: scripted bot | 1.0 |
| Recall: LLM agent | 0.976 |
| ROC-AUC, full test | 0.927 [0.871, 0.974] |
| PR-AUC, full test | 0.847 [0.727, 0.942] |
| ROC-AUC, unseen framework (midscene: 15 sessions, **2 fraud**) | 0.548 |
| ROC-AUC, unseen styles (encoded/sleeper: 25 sessions, **1 fraud**) | 0.339 |
| Reason coverage | 100% |
| Latency (4.10, 27,800 decisions, i7-13620H) | p50 1.63 ms, p95 5.57 ms, p99 7.34 ms, max 12.8 ms |

Cost per 1,000 sessions:

| Policy | Dataset prevalence | Real prevalence (0.00068%) |
|---|---|---|
| KYA | ₹1.41M | ₹166k |
| Rule baseline (v1.0.0) | ₹18.7M | ₹21.7k |
| Allow-all | ₹38.8M | ₹822 |
| Block every agent | ₹26.4M | ₹409k |

**Read honestly:**

- At the dataset's prevalence, KYA cuts expected cost 13× against the rule baseline and 27×
  against allow-all.
- **At the real prevalence, KYA costs more than both baselines.** Fraud is so rare that the
  friction on legitimate sessions dominates (₹20 per step-up, ₹150 per hold). The reason is
  D4: p_fraud never goes below 1.67%, and no prior shift is applied in the scorer
  (`fraud-prevalence.md` §3). The sweep's break-even prevalence is in `metrics.json`
  (`cost_sensitivity`). A deployed scorer would apply the prior shift (option b of D4). That is
  a change after the freeze, so it is reported here and not applied.
- **The unseen-framework and unseen-style AUCs rest on 2 and 1 fraud sessions**, so they say
  almost nothing either way; their intervals run from 0.29 to 0.80. The blind author's sealed
  cards produced only one fraud in test.
- **Ablation ladder** (dataset prevalence): allow-all ₹38.8M → rules ₹18.7M → actor lane
  ₹1.98M → + authority ₹1.48M → + allegiance ₹1.46M → full system ₹1.41M.
- **Schema stress:** base-only logs give AUC 0.52 (extended 0.927; without the name lookup
  0.861). The brief's six event types alone do not carry the signal. Most of it is in
  extended telemetry and the mandate context.
- **Fairness:** all 17 legitimate people in test used neither assistive technology nor a
  password manager, so that slice can't be compared. 1 of the 17 was held or blocked (5.9%),
  and 5 were stepped up (29%).
- **Campaign immunity:** 11 fraud sessions and 0 legitimate ones hit the hot list. All 11 were
  already blocked, so it saves nothing on test.
- **Grid check (from 3.1):** on a 1,000-step normalised grid, screenshot agents land 1.4% of
  their pointer clicks, people 1.3% and other software 0.7%. There is no grid signal; the
  hypothesis is not supported.
- **Hard mode:** not run (stretch goal, §5).
