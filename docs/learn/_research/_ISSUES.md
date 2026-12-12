# Things in the repo that looked wrong during research (report only; nothing was changed)

Collected from the 16 research notes (§16 of each) on 2026-12-12, at HEAD `b1a2f6e`. Each line names the note that has the details. Grouped by how much it matters.

## A. Conflicts with the books' hard rules (need the lead's call)

1. **`python kya.py service` reads `data/state/run_world.json`** (via `jobs/state_seed/__init__.py:66-71`, which loads its `plan` and `cards`). It is on the books' safe list, and the file is on the never-open list. The books will not start the service. (2.6.md)
2. **`python kya.py dataset check` reads `data/runs/<laptop>/runs/<run>/actor.out`** (`simulation/dataset/sources.py:70-90`; two fixed markers only, nothing printed). It is on the safe list, and `data/runs/**` is on the never-open list. Research agent R2-G ran it once (exit 0, counts only) before this was noticed. (2.15.md)
3. **The latency harness and the actor-feature budget test read all 545 logs in `data/raw/`, test split included** (timings only, no metric). Your call whether that touches invariant 6. (2.8.md, 2.15.md, 2.14.md)
4. **`actors/humans/CONSENT_FORM.md` has carried real first names since `e6de185`**, and its deadline reads "until 3 days", not a date. CONTEXT still calls these blanks. The books take nothing from it; the leak check scans for those names without printing them. (0.12.md)
5. The recommended read lock for `data/runs/**`, `data/plans/**` and `data/state/run_world.json` (CONTEXT §6, review problem 7 of 2.1) is still not in `.claude/settings.json`. (2.1.md)

## B. Code that may be wrong

1. `engine/lanes.py:388` raises `KeyError 'page_view'` on a base-only log (reproduced at `b1a2f6e`). (0.2.md)
2. `bank/app/routes.py:84` `_HTML_NUMBER` uses `\d`, so Arabic-Indic digits count as a filled amount, against step 1.10's own lesson. Not checked in a browser. (1.10.md)
3. No engine code emits `LOGIN_FAILURE_BURST` or `SCRAPING_PATTERN`, yet G08 and G11 list them as `must_cite`; the golden test passes because actor-lane codes are excluded. `LOG_INVALID` is in the catalogue and nothing emits it. (attacks-chapter.md, 0.8.md)
4. G08 and G11 are blocked by the cost rule at p = 0.5, not by the actor class (which only supplies reasons). Their exposure is ₹93,629 because balances aren't planted (`balance_inr` is never written). (2.8.md, attacks-chapter.md, 0.11.md)
5. A step-up that is never answered gets no `payment_outcome`. Flash messages use Western digit grouping (₹150,000.00). The device hash is only platform + screen size, so different machines can share one. (1.2-1.6.md)
6. A mandate limit of `5000.0` passes `mandate_problems` but can't be signed (fails closed). The 2-decimal limit on amounts isn't enforced. (0.3.md, 0.2.md)
7. No tests found for two fixes of the second 2.8 review (the per-class realism gate, the revoked-key thumbprint fence), though the docs say each has one. `test_a_copy_carries_its_parents_group` never checks the group. No test pins G07 citing `UNUSUAL_HOUR`. The reverse-lock test checks 8 of the 9 rules. (2.8.md, 2.15.md, 3.12.md, attacks-chapter.md)
8. `engine/tests/test_goldens.py:29` still lists `MANDATE_WITHIN_SCOPE` as not built; the engine cites it. (0.9.md)
9. Dependencies: the engine imports `lightgbm` (only in an optional extra); `websockets`, `referencing` and `interpret` aren't declared in `pyproject.toml`; `packages.find` leaves out `service`; `licences.md` has no entry for `anthropic`, `python-multipart`, `referencing`. (2.8.md, 2.4.md, 0.2.md, 0.1.md, 2.6.md, 1.2-1.6.md)
10. `results/latency/latency.json` was rerun during research and has since been committed in `36532bf` (p95 5.07 ms; the 97.1 ms max of the first 2.11 run is written only in `authenticity-lane.md:55`). `LIMIT_MS` applies 100 ms to the max, not to the p95. (2.14.md)

## C. Docs that disagree with the code or with each other

- Counts: CONTEXT says 93 reason codes (95 at HEAD), 17 extended event types (18), contract 1.14.0 / catalogue 1.1.0 (1.16.0 / 1.2.0). (0.2.md, 0.8.md)
- `MODEL_CARD.md:81` and `training/actor_model.py:456` say realism AUC 0.572 / bots 0.608; the kept result is 0.546 / 0.547. The card calls validation "calibration only", but validation also picked the settings. (2.8.md)
- World size: docs say ~18 MB and May–Oct; it is 25,646,637 bytes and runs to 31 Dec; `synthetic-world.md` "What came out" describes the old world. (1.12.md)
- Assumption A2 says the `upi` rail stands for IMPS and NEFT with a name lookup; the code puts both on `generic`, with none. (1.12.md, 1.2-1.6.md)
- "₹0, local models only" is still written in AGENTS.md §8, `actors/AGENTS.md`, B13, `licences.md`, `.env.example` (which also lacks `ANTHROPIC_API_KEY` and names `OLLAMA_HOST` where the code reads `OLLAMA_HOST_URL`). (2.4.md, 0.1.md)
- Shared volunteer customers: 29 in `dataset-v1.md` and `splits.py`, 30 in CONTEXT and PLAN. CONTEXT's "51 / 17 / 17" are sessions; people are 43 / 13 / 17. DATASET_CARD says "8 task cards" and "4 laptops"; PLAN says 7 recorded and 3 laptops. Sign-up runs 43 vs 44. (2.1.md, 2.2.md)
- `dataset-v1.md:48-49` still says "Not frozen yet". (2.15.md)
- `EVENTS.md:26` says `telemetry.js` writes `page_view` (the server does); docs say the server writes `form_submit` (only telemetry.js does); EVENTS.md says the schema enforces the privacy rules. (0.2.md, 1.2-1.6.md)
- `engine/evidence.py:18` says fusion is PLAN 2.8 (it is 2.12). `lanes.py` page comments at 197 and 276 look swapped. `mandate_rules.py:13` says date rules block (they step up). (0.6.md, 2.9.md, 2.6.md)
- Review counts in PLAN/CONTEXT ("4 bugs", "2 minor bugs", "4 bugs and 2 risks") don't match the itemised lists. (1.7–1.9.md)
- `gateway-signatures.md:17` and `:79` and the CONTEXT §6 "no rule floor" limit are stale since 2.11; `:55` says a malformed signature never reaches the registry, but the lookup runs before the policy check. (1.9.md)
- `signatures-and-keys.md` cites design p.32 for a phrase not found in the extracted text. `AGENTS.md:191` says RFC 9421 was decided in 1.9 (it was 1.1). `payee-identifiers.md` follow-up is stale. (1.1.md)
- `rule_based.py:50-52` (frozen) calls the RBI source a "first-time-transfer hold", the press framing the step's lesson warns against. The freeze test's docstring says "three locks" and lists four. (1.11.md)
- `decisions/README.md` says "eighteen we added" and doesn't index 10 decision files, including `agent-adapters.md` and `agents-on-claude-haiku.md`. `tests/AGENTS.md` lists three test files that don't exist. `test_every_area_folder_is_in_the_table` checks one direction only. (0.1.md, 0.10.md)
- `agent-adapters.md` says every mode is capped at 40 steps with thinking off; the screenshot mode has a 40-minute limit and the qwen3-vl tags always think. (2.4.md)
- `plan.py:35-37` says the test window is 12 days (13 by the dates); `schedule.py:50` `MANDATE_DAYS` unused; bots planned "60/20/20" but `window_counts` gives 10/2/2. (2.1.md)
- The ×2 exposure is written ₹1,87,257 (₹1,87,258 by the arithmetic). `416efd2` edited golden files with no contract bump. (0.11.md)
- LEARNING_LOG:634 says "400 per property"; the failed-signature property runs 6 cases. (2.10.md)
- The roster prints "Runs qwen3…" though agents moved to Haiku; label schema and LABELS.md describe `model` as an Ollama tag. (1.8.md, 0.5.md)

## D. Found by the 2.11 research note (at `36532bf`)

1. `docs/decisions/README.md:36` still describes 2.11's rule as it stood before the review ("any failed signature check…") and leaves out bots. (2.11.md)
2. The page labels in the comments at `engine/lanes.py:197` and `:276` are swapped. (2.11.md)
3. The 1.9 note at `docs/PLAN.md:504` still reads as an open question, though 2.11 settled it. (2.11.md)
4. `MANDATE_ABSENT`'s template begins "An agent…", but since 2.11 it also fires for bots. (2.11.md)
5. `engine/AGENTS.md` describes a `lanes/authenticity/` folder that doesn't exist; the lane lives in `engine/lanes.py`. (2.11.md)
6. Book note, not a bug: at p_fraud = 0.5, every payment of ₹3,500 or more is cheapest to block, a person's too. G06 is blocked by cost today, not by its class. PLAN's note on 2.12 covers this. (2.11.md)

## E. Found while writing the pilot chapter (1.9)

1. **The 1.9 review is counted two ways.** `docs/PLAN.md:290` and `docs/CONTEXT.md:33` say the security review "found 4 bugs and 2 risks"; `docs/decisions/gateway-signatures.md:83-92` lists eight findings. The chapter shows the eight rows and names both counts.
2. **main moved past the pin while the books were being written** (commit `4a56c38`, contract 1.17.0, and uncommitted work on fusion in `engine/`). Not a repo problem: the books stay at `36532bf`, and `capture.py` now records every capture in a private copy of the pinned commit (`git archive` of an allowlist that never names the blind folders), so the lead's working tree is never read or touched.
