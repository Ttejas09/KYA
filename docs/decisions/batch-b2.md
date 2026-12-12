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

