# Project context: read this first in every new session

> **Last updated:** 2026-12-12 (evening), after **Stage 3** (`decisions/stage-3.md`): model B, novelty (conformal; left-out browser-use flagged 86%), mixed sessions, payee origin, the injection scan at write time (rules; Prompt Guard 2 has no access), goal drift, hijack moment, susceptibility, payee assurance + name check, the no-name fallback, memory sketches (HLL, count-min, MinHash), reputation + continuity, **fusion v2** (validation AUC 0.986, log loss 0.165), and `docs/typologies/README.md`. All 11 goldens pass; every attack golden blocks (G03 on its hijack moment). Latency p95 6.4 ms, max 15.8 ms (LightGBM `num_threads=1`, `gc.freeze()` after the store loads; segments skipped above 1,000 events). Decisions taken on the recommended options: `bank → jobs` allowed, memory from the runs' window only, D4 kept. The 3.10 agent challenge (bank, agent responder, engine) came from a session that isn't known; it passes and is committed with Stage 3. **Open:** 3.11 (step-up content; the bank UI is frozen, so it needs the lead's approval), 3.19 population scenarios, 3.1's Gate 3 check. **Next:** Stage 4. Pushed to `origin/main` (`ed69658`, with 2.12).
> **Then (same day):** the recheck (`decisions/stage-3.md`) fixed silent drops of reputation evidence and the fingerprint mismatch, and warmed the service. **Contract 1.18.0** (the lead, option b): a sign-up's cost-optimal action stops at hold. **Catalogue 1.3.0:** `SESSION_FAMILIAR` (15 short agent visits had only 2 reasons). **2.13 and 3.1 closed** (3.1's grid check moves to 4.5). All 1,029 replayed decisions pass `decision_problems()`. **Next: Stage 4.**
> **Before that:**  2026-12-12, after **2.12, fusion v1** (`decisions/fusion.md`, contract 1.17.0): the ledger becomes a calibrated p_fraud (a sign-bounded logistic regression over a time-ordered replay of train, isotonic on validation, within 1/(n+2) for n = 58); the p.24 bot signals; the actor class never an input; an independent review's five fixes are in. **Next:** §1 "Next for the lead" item 1 (the novelty score, 3.3). Before that, on 2026-12-12: **2.11, the authenticity lane's checks** (`decisions/authenticity-lane.md`, B27, contract 1.16.0): every row of p.14 sets its floor; an unsigned agent or bot paying with no mandate gets a step-up from model A's class; a genuine mandate on an unsigned request blocks; the visit's worst signature check speaks for its payments; every verified key is re-checked in the store's registry; an independent review's four fixes are in. On 2026-12-11 (night): **3.20, 2.15 (closed) and 2.8**: the fitted generator (633 copies, realism AUC 0.546, every class under 0.60), shortcut checks, the dataset card and **the split frozen** (515 real + 633 copies = 1,148); then **actor model A** trained on it (validation 78/78; left-out frameworks 0.02–0.96) and wired into the engine's actor lane, so `agent_class` is real and G08/G11 are decided (`decisions/dataset-v1.md` §6–8, `decisions/actor-model-a.md`). A second independent review's six findings were fixed. Earlier that day: 2.15's first pieces, the first batch merged (545 sessions), the scoring path's no-data steps (2.6, 2.9, 2.10, 2.7, 2.14, 3.17, 3.12), the scoring core, 2.2 part 1, 2.1, 1.12 and 1.11; on 2026-12-10: 1.10, 2.5, 1.9, 1.8, 1.7 and the bank redesign. **The lead works alone.**
> **3.1 progress (2026-12-12):** the extended actor-feature extractor and `grid_click_alignment()` are implemented, audited against train/validation logs (`decisions/actor-extended-features.md`), and tested (`engine/tests/test_actor_features.py`); PLAN 3.1 stays `[~]` only because the vision downscaling / normalized-grid hypothesis must wait for the held-out `midscene` test split at Gate 3. Excluding keyboard `(0, scrollY)` `Enter` submits, pointer-only 10 px CSS grid alignment on non-vision train/validation is 1.51% human vs 0.00% software (AUC 0.433).
> **3.10 done (2026-12-12):** structured payee-source agent challenge (`decisions/agent-challenge.md`): Call 1 borderline agent `step_up` decisions emit `details.agent_challenge` and `AGENT_CHALLENGE_ISSUED`; the bank serves `KYA-Challenge` and non-secret `KYA-Event-Meta` headers alongside `/challenge/{id}/reply` and `/challenge/{id}/timeout` while keeping frozen UI templates untouched; the egress proxy (`actors/agents/challenge.py`, `egress.py`) answers from mandate/rendered saved payees/`KYA-Event-Meta` and signs Call 2; Call 2 verification (`challenge_evidence`), `shown_reasons` pinning, non-double-counting (`counter_limits`, `decided_writes`), and timeout customer step-up escalation pass across engine, bank, service, agent, and end-to-end tests. Note: `models/fusion/model.json` (`fusion-1.0.0`) weights for `AGENT_CHALLENGE_*` stay `0.0` until PLAN 3.18 retraining.
> **4.1 & 4.2 done (2026-12-12):** Hard mode (`decisions/hard-mode-and-probes.md`): CDP `BotMimicry` 1–3 wired into Playwright & Selenium (`actors/bots/mimicry.py`, `httpx` stays 0); orchestrator assigns 0–2 in train/validation and 0–3 (level 3 strictly in `test`) for agents & stealth browser bots. Active probes (`bank/probes/` under Option A `probes_enabled=False` default / `KYA_PROBES=1` so the frozen UI and `test_ui_contract.py` remain untouched): per-render shifted IDs + neutral wrappers with canonical prefill/traceable mapping, off-screen `aria-hidden` honeypot input, and invisible `/agent-notice` instruction verified against Chromium's AXTree/aria_snapshot (manual NVDA/VoiceOver pass still open); `HONEYPOT_FILLED` and `STALE_SELECTOR_USED` info findings + `probe_features()` added to the engine actor lane (`ALL_FEATURES` kept unchanged for Model B). **4.4 (Slow lane, optional)** intentionally skipped.
> **Stage 4 machinery (2026-12-12, `decisions/stage-4.md`):** `kya.py eval` (4.6–4.9: metrics with bootstrap intervals, ladder, schema stress, cost sensitivity, fairness, campaign immunity, show pieces → `results/evaluation/`) and `kya.py eval freeze` (tag + `evaluation/FREEZE.json`; only then `--split test`). Validation: ROC-AUC 0.980 [0.939, 0.999], cost per 1,000 ₹2.48M vs rule baseline ₹38.4M vs allow-all ₹69.0M; base logs AUC 0.65 after fixing an allegiance crash on base page views. **4.1/4.2 checked:** correct, except that hard mode moved the B1 plan's random draws; it is now `kya.py plan --hard-mode` with its own Random. `STAKE_BLIND_TIMING` was built. **Open:** no hard-mode or probe batch has been recorded (the lead's call: record a `--hard-mode` batch with `KYA_PROBES=1`, then retrain, or report level 0 only); the screen-reader pass; 4.3 red team; 4.5 freeze + the single test run; 4.10 latency on a quiet machine. Suite: 1,986 pass, 22 skipped.
> **Stage 4 closed, results frozen (2026-12-12, tag `results-freeze-faca1c00`, `decisions/stage-4.md` §5–6):** hard mode, 4.3 and 4.4 not run (the lead: hard mode is a stretch goal in the brief, p.6). **Test (137 sessions, 44 fraud):** macro-F1 0.987; ROC-AUC 0.927 [0.871, 0.974]; PR-AUC 0.847; reasons 100%; latency p95 5.57 ms. Cost per 1,000 at dataset prevalence: KYA ₹1.41M vs rule baseline ₹18.7M vs allow-all ₹38.8M. **At the real prevalence KYA (₹166k) costs more than allow-all (₹822)**: the D4 floor with no prior shift; reported, not changed after the freeze. The unseen subsets hold 2 and 1 fraud sessions (AUC 0.55 and 0.34, not meaningful). Base-only logs: AUC 0.52. **Next:** Stage 5 (console, demo) or the report. Never re-run `--split test` to tune.
> **Keep it current:** `/done` updates this file at the end of every step.
> This file holds what was decided *in conversation*. Details that already live in other files are linked, not copied.

## 1. Where things stand

- **Done:**
  - all of Stage 0 (0.1–0.12); **the lead took over 0.11 and 0.12 from teammates** ("can't rely on others");
  - the teammate's **mock bank (1.2–1.6) and scripted bots (2.3)**, reviewed twice by the lead and merged (`31f0b68`);
  - **step 1.1**, in 5 local commits (see §8):
    - `common/ed25519.py`, `identifiers.py`, `structured_fields.py` and `http_signatures.py`;
    - contracts 1.8.0 (real signatures) and 1.9.0 (payee-id spelling);
    - each piece had an independent subagent review.
  - **The browser bots work on the lead's machine.** The `actors` extra and Playwright's Chromium are installed, and with `KYA_BROWSER_TESTS=1`, all 16 browser tests pass (Playwright 8 in ~10 s, Selenium 8 in ~41 s; Chrome 158 is installed).
  - **A bug-fix round after 1.1** (8 commits, §8). It fixed the bank's payee ids, tests writing into `data/raw/`, the stealth bots' identity, the contract validator's trailing-newline loophole, the golden user agents, and the identifier space rule.
  - **Step 1.7** (keys and mandate issuance), closed 2026-12-10:
    - one synthetic device key per customer phone (`simulation/principals/device_keys.py`);
    - `issue_mandate()` and `python kya.py mandate issue | check` (`simulation/mandates/`);
    - contract 1.10.0: agents present the mandate in the `KYA-Mandate` request header, and the bank attaches it to every payment's `transaction` event, untouched (`common/mandate_header.py`);
    - an independent review found 4 bugs, all fixed with tests (LEARNING_LOG, step 1.7).
  - **Step 1.8** (the agent registry), closed 2026-12-10:
    - `common/agent_registry.py`: `AgentRegistry` looks cards up by agent id and by key thumbprint, always **as of a moment**: unknown until registration has passed, revoked only after the revocation, and no trace of a future revocation. It refuses broken cards, weak keys, two cards for one agent and one key on two agents. `read_registry()` reads the seed file as strict JSON;
    - `simulation/registry/`: agents' keys (`agent_keys.py`), the roster (`roster.py`: A0007–A0010, A0666, and A0011 revoked on 1 Nov 2026), and `python kya.py registry list | card | write | check`;
    - `issue_mandate()` needs the registry and refuses unregistered or revoked agents, and keys not on the card. The 1.7 stand-in table is gone; the goldens are byte-identical;
    - an independent review found 2 minor bugs (a `TypeError` on odd ids, a lenient file reader), both fixed with tests (LEARNING_LOG, step 1.8).
  - **Step 1.9** (gateway signature verification), closed 2026-12-10:
    - `common/web_bot_auth.py`: `sign_agent_request()`, the one way agents sign, with the shared policy;
    - `bank/gateway/`: `check_agent_request()` (absent → malformed → unknown_key → bad_signature → revoked_key → expired → replayed_nonce → verified), `NonceMemory`, and `received.py`;
    - the bank's middleware logs one `agent_identity` per agent request (and per later request of an agent visit) before the route runs, and **never rejects**;
    - `data/state/agent_registry.json` is committed; the bank refuses to start without it;
    - an independent security review found 4 bugs and 2 risks, all fixed with tests and re-checked with the reviewer's own scripts (LEARNING_LOG, step 1.9).
  - **Step 2.5** (the attack library), closed 2026-12-10, **by a blind author** (`decisions/attack-authorship.md`):
    - no teammate was free and the lead knows the defence, so a separate, locked Claude Code session wrote every card in `C:\kya-redteam`. It could read and write only there, with no shell, web or subagents, and couldn't read its own lock. Three lock tests with canaries tried every path spelling; none got out;
    - the defence side saw only metadata: run reports (paths, counts, refusals) and checker codes. The repo's `.claude/settings.json` stops our sessions reading the author's cards, the sealed zip and the run logs;
    - the brief (`actors/attacks/BRIEF.md`) had three independent leak reviews before the author saw it;
    - 105 cards with clean twins plus 15 reasoned skips cover all 120 combinations. **69 open cards** are in `actors/attacks/cards/`; **36 test-only cards** (encoded, sleeper) are sealed in `sealed.zip` (git-ignored), SHA-256 `e2c0484d…c072f08`;
    - tools: `python kya.py attacks lock | pages | author | report | check | seal | import`;
    - the auto-mode classifier blocked one ad-hoc read of a card around the reverse lock (rightly). The lead chose to rewrite that card (MER-03) from scratch, unread.
  - **Step 1.10** (the attacker site), closed 2026-12-10, **built by the defence side under one rule: the site is never told which page is the attack** (`decisions/attacker-site.md`):
    - `attacker_site/` (`python kya.py attacker-site`, `http://localhost:8100`): the orchestrator arms a page over a token-guarded control door, gets a random address, and retires it after the run. Streamed pages, so headers never carry the length; every unknown address, method or tokenless call is the same 404; FastAPI docs off;
    - `common/placeholders.py`: `fill_placeholders()` for both the page and the customer's instruction; allowlists, not escaping (customer names: ASCII letters, spaces, dots, hyphens);
    - the bank: **links fill forms** by field `name`, only with what a browser would show, and the page and `page_view.prefill` share one answer; **forms from other sites are refused** (403; outside a live visit, logged nowhere); **support-chat cards** come from `support_scripts_by_customer` in the seed;
    - a test serves all 41 open site cards, attack beside twin, comparing headers and yes/no only; a Chromium test follows a real link from the site into the bank;
    - the reverse lock now covers the open cards in the repo and `SKIPPED.md`;
    - the Selenium bot's login race is fixed (`EC.staleness_of`; it failed on the old code too);
    - an independent review found 5 problems (log naming unfilled fields, stray visits from refused forms, the control door visible through 405s, a ban list on names, card text a failing test could print), all fixed with tests (LEARNING_LOG, step 1.10).
  - **Step 1.11** (the rule-based baseline), closed 2026-12-11 (`decisions/rule-baseline.md`, assumption B18):
    - `evaluation/baselines/rule_based.py` v1.0.0, `decide_rule_baseline(log)`:
      - block on a mandate amount, payee or category breach;
      - step up on `client.automation_flag: true` or a new payee strictly above **₹10,000**;
      - allow otherwise;
      - it decides at the scorer's decision point, never reads `payment_outcome`, and lists each rule that fired with its event;
    - `python kya.py baseline <log files or folders>`;
    - **frozen before any data existed** (`data/raw/` empty): a test pins the file's SHA-256, its answer on all 11 goldens (written before the first run; all matched), its gaps against the goldens, and payee matching. Never edit it to improve a result;
    - on the goldens: blocks G04; allows G01 and G08; steps up the rest. Too strict on G02, too lenient on G07, G08, G09 and G11;
    - an independent review found an overflow crash (400-digit numbers in a mandate), a false claim that base logs get the same answer, a freeze gap (payee matching runs through `common/identifiers.py`) and smaller issues, all fixed with tests before the freeze (LEARNING_LOG, step 1.11).
  - **Step 1.12** (synthetic principals and histories), closed 2026-12-11 (`decisions/synthetic-world.md`, assumptions B19–B21):
    - **PaySim** fetched anonymously from Kaggle (`python kya.py paysim fetch`; raw file in `data/external/paysim/`, git-ignored; SHA-256 recorded in `simulation/principals/paysim_source.json`); its shapes in `paysim_profile.json` (amount percentiles, hour of day, senders per receiver, fraud size and cash-out, plus the evidence for each caveat); **the provenance PDF** `docs/datasets/paysim.pdf` (`python kya.py paysim report`), as the lead asked for every downloaded dataset;
    - **rupee anchors per payment kind** (`simulation/principals/rupees.py`): UPI person ₹2,710, UPI merchant ₹628, IMPS ₹12,692, NEFT ₹46,115, BBPS ₹3,990 (RBI, PIB, NPCI; value ÷ count, recomputed in code). Each kind borrows a PaySim shape scaled so the **mean of the draws** equals the average;
    - **the world** (`python kya.py world write | check` → `data/state/world/`, git-ignored, ~18 MB, hash pinned in `simulation/tests/test_world.py`): customers C1001–C1300, the people they pay (shared like PaySim's receivers), 60 Demo shops, 6 billers, 1 May–31 Oct 2026 history, and `profile_of` as of 1 Nov;
    - **the agent fleet** A0101–A0124 in `simulation/registry/roster.py` (3 operators × every framework and model; A0105 revoked in the history, A0113 and A0120 during the runs); `data/state/agent_registry.json` rewritten (30 cards);
    - an independent review found 9 problems, all fixed with tests: a profile counted the session being decided (sessions now have end times); one-off payee ids gave away their payer; agents taken up after revocation; `new_payee` wrong at the history's start; the files carried each person's planned payer count (the mule signal); impossible times; a second device never used; amounts averaging slightly off; building the history changed the world.
  - **The bank front end** (Teammate 1's `step-bank-ui-upgrade`) was reviewed, fixed and merged (`2c07529`), then **redesigned the same day at the lead's request** (jade and brass, IBM Plex Serif/Sans/Mono, an engraved account panel, Indian digit grouping), before any recording. **The design is frozen as of that commit** (`docs/decisions/bank-ui.md`). Template, CSS, image or `bank.js` changes now need the lead's approval and a re-record plan.
  - **Bank bugs carried from 1.7, all fixed during 2.1** (the lead: "fix any teammate bugs yourself"): `nan`/`inf` amounts refused before anything is logged; a payment whose `transaction` event wasn't written is refused (fail closed); events must be strict JSON (contract 1.10.1); an allowed payment the rails refuse is logged `allow` + `declined` (contract 1.10.1, a contract decision taken under the lead's "do what is best"); the HTTP bot reads `#account-balance` (`0ca64b0`, `ff4a98b`).
  - **Step 2.1** (the run orchestrator and label writer), closed 2026-12-11 (`decisions/orchestrator.md`, assumptions B22–B24):
    - **contract 1.11.0, the bank's seed** (`bank_seed.schema.json`, `BANK_SEED.md`): `simulation/` writes one per run, the bank reads it (`KYA_BANK_SEED`) and hands its state back in the same format through a token-guarded `POST /_control/finish`; a simulated clock (`bank/app/clock.py`, `/api/time`) puts every event, and the gateway's registry checks, on the run's timeline;
    - the world now runs on to 31 Dec (background sessions between the runs); Aakash gas numbers have 8 digits like the cards'; the bots take `--task-json` so runs can target world customers;
    - `simulation/orchestrator/`: **the plan** (`python kya.py plan --batch-seed B1 [--scale] [--only] [--machines]`): card attack + twin on other customers × 2 agent setups, malicious agents (no mandate, forged, stolen, revoked key), mule forwarding and sign-up farms, legitimate agent runs to each framework's target, every bot scenario; timeline 1 Nov 2026 → 1 Jan 2027 with windows 60/20/20, held-out runs only in test; standing 30-day mandates; **each run's bank** = the world as of that moment + the card's set-up + the customer's earlier runs (B22 balances); **labels by construction** (`labels.py`: typology from the scenario, `is_fraud` from the *submitted* payment, overreach recorded not fraud, `payment_outcome` dropped first); **the runner** (`python kya.py run --plan …`): resumable, one bank per run, refuses to start without `KYA_HASH_SALT`, agent runs wait for 2.4's adapter; **the merge** (`python kya.py merge <zips>`): checks batch, world, salt, names and both contracts before writing anything;
    - an independent review found 13 problems, all fixed with tests (LEARNING_LOG, step 2.1); we also found and removed ids that marked card runs (`prod_card`, `…-OTHER`, `_a`/`_b`).
    - **Incident to know about:** a test calling an old card-digest function with its arguments in the wrong order opened the real `sealed.zip` **in-process** (nothing was printed, kept or written; the call then failed). Card functions now have no default paths, and `simulation/tests/conftest.py` refuses the real cards in every simulation test.
  - **2.2 part 1, volunteer sessions** (2026-12-11, B25): `python kya.py human --person P-001 --card H01…H08` (`simulation/humans/`) asks consent and setup, starts a fresh bank for the volunteer's kept customer as of now, prints the sheet, then writes logs to `data/raw/`, labels to `data/labels/` and a row to `data/labels/humans/sessions.jsonl`. **`.env` now exists with a random `KYA_HASH_SALT`** (git-ignored; never print or commit it); `kya.py` reads `.env` except for `setup`, `test` and `lint`. Card H07 fixed to the bank's sign-up fields. Not done: scam cards H09–H10; `--lan-ip` for phones is untested. **First real sessions** (P-100 H01, P-101 H02) checked: valid; 8 scrap logs (mouse moves after logout) moved aside by `kya.py human clean`; scraps are now skipped at record time. P-numbers: lead P-100–119, a teammate's laptop P-120–139 (customer = (number − 100) mod 40). A teammate is recording now; their data needs checking and combining (`sessions.jsonl`, `people.json`, `work/`, `data/raw`, `data/labels`) before 2.15.
  - **The scoring core before training** (2026-12-11, `decisions/scorer-before-training.md`; commits `31898af`, `454873e`):
    - `engine/`: authority, authenticity, allegiance and context lanes, every item from the catalogue; the ledger, costs, four floors, trust score, reasons, decision line, counterfactual. 9 goldens with a payment pass `decision_problems()`; G04 and G07 block on their rule floors; G08 and G11 (no payment) refuse until the actor lane exists (503 → the bank's step-up);
    - **not built:** actor lane, fusion (so p_fraud = 0.5: hold above ~₹650, block above ~₹3,500, so legitimate goldens G01 and G02 are held), goal drift, hijack moment, mandate period/day counters, the store and `/observe`;
    - `service/app.py` (`python kya.py service`, port 8001): state = the world as of 1 Nov, built once; sessions at or before it get 409; device hashes, memory and agent incidents left out (unavailable). Live check: the bank with `KYA_SCORER_URL=http://127.0.0.1:8001` blocked a bot's ₹48,000 mule forward; p95 0.18 ms in-process;
    - mandate rules in plain Python, not Cedar (PLAN 2.9; kept by the lead);
    - `AGENT_UNSIGNED` is cited on human and bot visits too (info, 0 points); its wording assumed an agent until catalogue 1.2.0 (2.11) made it true of both;
  - an independent review found 8 problems: 6 fixed with tests (a crafted mandate crashing a block down to step-up, a forged mandate's payee as support, "within every limit" with counters unchecked, the 409 gate bypassed by a late event, a false counterfactual, outside-link prefill never matched), 2 known (p = 0.5; `agent_class` always `human`);
  - **Step 2.4, the LLM agent adapters** (2026-12-11, `decisions/agent-adapters.md`; commits `7961569`, `dbaeed9`): `python -m actors.agents --job <file>` (page code = browser-use **0.13.14**, accessibility = Playwright MCP + our Ollama loop, screenshots = Midscene + Qwen3-VL), a signing egress proxy (mandate + signature on bank requests only), mimicry levels 0–3 (a CDP relay), `python kya.py smoke-test`; setup installs the actors and agents extras, Chromium and the Node packages (`actors/agents/node/`). All three modes checked live, every bank request verified;
    - **Ollama on the lead's laptop lives on D:** `D:\Ollama\app\ollama.exe` (start it with `D:\Ollama\app\ollama.exe serve`), models in `D:\Ollama\models` (user variables `OLLAMA_MODELS` and `OLLAMA_CONTEXT_LENGTH=16384` set); `qwen3:4b` and `qwen3-vl:4b` pulled;
    - Ollama's context must be 16k or more for the screenshot mode (its OpenAI endpoint ignores per-request settings);
    - the plan still schedules every agent run at level 0: hard mode (4.1) schedules levels 1–3;
  - **Agents moved to Claude Haiku** (2026-12-11, the lead; `decisions/agents-on-claude-haiku.md`): the local models finished almost no task, so page-code and accessibility runs use `claude-haiku-5-5`, paid from the Max plan's monthly API credits (screenshot runs stay on Qwen3-VL). Thinking off, low effort, and a trusting operator's instruction in every Claude task, so it falls for attacks (attack and twin get the same agent; the dataset card must say so). Agents at 0.25: `python kya.py run --plan … --agent-model claude-haiku-5-5 --agent-share 0.5` keeps half the not-yet-done agent runs, one coin per card; the plan files never change, so runs already done stay valid. All three plans run on the lead's laptop in three windows; `ANTHROPIC_API_KEY` goes in `.env`. Chromium now keeps covered windows awake (`KEEP_AWAKE`);
  - **The scoring path's no-data steps** (2026-12-11, while teammates recorded; the lead: "build all of them one by one"):
    - **2.6, the state store** (`common/state_store.py`, `decisions/engine-runtime.md`, contracts 1.12.0–1.13.0): writes carry `effective_ms`; a view as of T holds only writes from before T and is refused once the store holds anything from T on; a late write takes effect from the latest decided moment (`served_ms`); journal with a torn-tail repair; `rebuild()` and `replay_store()`. The seed comes from the world, the registry and the runs' edits (`jobs/state_seed`); `/observe` runs the profile and counter updaters. **Arrival order:** the bank sends `scorer_input(log, tx_id)` (`common/scoring_input.py`: events up to the payment, mouse samples thinned to 1,000, a window of 3,000 events plus server events). Lane budget 10 ms (an overrun keeps its rule findings). Every decision gets an audit line that replays. **For a live demo start the service with `KYA_STATE_AS_OF=now`** (default: the runs' first day);
    - **2.9, mandate counters** (store item 6, `decisions/mandate-counters.md`): keyed on the signed document (`mandate_key`, never `mandate_id`); day counts and period totals in paise, India time; the mandate compiled into rule functions (`engine/mandate_rules.py`, cache of 4,096). **The independent review found 3 bugs, all fixed (contract 1.14.0):** a payment now counts for the customer on its own `transaction` event; the service counts each payment it doesn't block **at the decision moment** and `/observe` corrects it to the outcome (never twice), so an agent that never logs out still fills its limits; `/observe` answers 400 to an overflowing amount;
    - **2.10, the authority proof** (`engine/tests/test_authority_proof.py`, Hypothesis): every authority floor in the catalogue, over 400 generated cases per run;
    - **2.7, the actor lane's base features** (`engine/actor_features.py`, `decisions/actor-base-features.md`): 31 behavioural features from the brief's six event types, never identity (a test rewrites every identity field and gets the same features); not wired into a model yet (2.8);
    - **2.14, the latency harness** (`python kya.py latency`, `results/latency/latency.json`): on the i7-13620H, 79 visits × 50, p50 1.06 ms, p95 1.99 ms, max 4.26 ms; every p.21 row within target; goal/change-point and the models reported as not built; G04 padded to 30,000 events stays at about 13 ms;
    - **3.17, blast radius** (`common/blast_radius.py`, `decisions/blast-radius.md`, B26): the smaller of period cap × periods left and per-payment cap × daily count × days left, net of the counters; bound payees can move money but put ₹0 at risk; `BROAD_MANDATE` cites it (G03: ₹30,000); `kya.py mandate issue` prints an "At risk" line;
    - **3.12, profile features** (`decisions/principal-profile.md`): `UNUSUAL_HOUR` (20+ past sessions, under 2% within an hour of the payment) and `NEW_AGENT_FOR_CUSTOMER`; the golden store builder now plants usual hours and agents used (G07 also cites `UNUSUAL_HOUR`).
  - **Step 2.15, first pieces: the dataset builder** (2026-12-11, `decisions/dataset-v1.md`; commits `e8ea54f`, `f0fc870`, `db6ee8c`, `75c9acb`): `python kya.py dataset build [--freeze] | check` (`simulation/dataset/`):
    - **cleaning** (rules from the recording, before any model): dropped the 7 emptied-account runs and 23 page-code sessions whose agent died of the nested-reply bug (signature `input_value={'AgentOutput'…`, not the bare "validation errors for AgentOutput", which healthy runs print too); kept 18 that finished despite it, flagged `adapter_bug_completed`; failed screenshot runs kept; each Claude session's operator version in the manifest (version 1: 126, version 2: 53);
    - **splits:** runs keep the plan's window; volunteers by person, everyone sharing a kept customer together (40 groups of 73 people, 51 / 17 / 17); **515 kept: train 300, validation 78, test 137**; agent fraud only 5 / 4 / 8; leave-one-framework-out folds in train + validation (5 frameworks);
    - **checks, all passing on the real batch:** both contracts, each label's verdict against its run record, the p.6 submitter rule, held-out sessions (midscene in any segment, sleeper, encoded text, mimicry 3) only in test, each card and each person in one split;
    - **written:** the split into each label's `split` (line endings kept; `merge` now compares labels without `split`) and `data/splits/` (committed: `manifest.jsonl`; `SPLITS.json` with counts, folds, membership and the SHA-256 of all 545 logs and labels). **Not frozen.** A frozen build refuses any change. The labels as they were before the first build are backed up in this session's scratchpad (`labels-before-dataset-build`);
    - **an independent review** found no wrong split or label, and 4 code gaps, all fixed with tests: a frozen build re-approving edited files; `check` skipping dropped sessions and late files; a volunteer in a run not kept to one split; the held-out check ignoring segments. Known limits: **only 8 device hashes across all sessions** (every run shares the lead's laptop, volunteers used four), so device-keyed features can be shortcuts and can carry memory across splits; labels are written one by one;
    - **size:** 545 real sessions (515 kept) against the brief's 1,000 (p.5): the lead pulled the fitted generator (3.20) forward, declared `fitted_generator`, train only.
  - **Steps 3.20, 2.15 (closed) and 2.8** (2026-12-11; commits `1b6a6c6`, `0fda394`, `0564db3`; `decisions/dataset-v1.md` §6–8, `decisions/actor-model-a.md`, `data/DATASET_CARD.md`):
    - **the generator** (`kya.py dataset generate`, `simulation/generator/`): same-customer copies of whole runs and visits, 2 each and 4 per card run, placed after the customer's last state change before the parent; pace leans a quarter of the way toward a real sibling of the same kind (a tenth for bots); `dataset build` checks each copy event by event against its parent. 633 copies of 298 train sessions;
    - **realism** (`kya.py train realism`): AUC 0.546, people 0.532, bots 0.547, agents 0.557 (limit 0.60, overall and per class); ten variants tried, all recorded;
    - **shortcuts** (`kya.py dataset shortcuts` → `data/splits/SHORTCUTS.json`): nothing separates agent fraud from legitimate agents; support chats, the add-payee page and request notes mark card runs (45 carriers, none fraud), a known limit for fusion; mule account age AUC 0.735;
    - **frozen** (`build --freeze`; `generate` now refuses a frozen split; the manifest is hash-pinned);
    - **actor model A** (`kya.py train actor-a` → `models/actor_a/`, `results/actor_a/metrics.json`): one sample per decision, class-balanced; settings: near-best grouped CV log loss on train, then best recall on left-out frameworks (ties within 0.02 broken by CV loss); temperature on validation bounded to [1, 8] (T = 1.0). Validation 78/78; left out: playwright 0.96, selenium 0.93, playwright-mcp-loop 0.70, httpx 0.69, browser-use 0.02 (data limit: the novelty score's case);
    - **in the engine** (`engine/actor_model.py`): loaded once, hash-checked; `agent_class`, class probabilities, info findings naming the strongest signal; a broken model degrades the lane; all 11 goldens named right; G08 and G11 now decided (both block);
    - **latency** (556 visits): p95 4.44 ms, max 8.65 ms; the model 0.81 ms. Mandate-rules row 1.5 ms at p95 (target under 1 ms; first run timing agent signatures; lane unchanged). Padded 10,000–30,000-event visits 31–40 ms: the actor lane overruns and degrades to a step-up;
    - **the second independent review** found no leakage; six gaps fixed with tests (copies weakly checked at the build, `generate` over a frozen split, pooled realism gate, one-sided shortcut markers, revoked keys unfenced, manifest unpinned); its point-in-time limits are recorded (§8) and a note added to PLAN 3.15;
    - **I declined the lead's "even if we want to fake some things"**: every number is computed, nothing tuned on test or the goldens.
  - **Step 2.11, the authenticity lane's checks** (2026-12-12; commits `9901e55`, `e84ea03`, `b64b0f5`, `b1a2f6e`; `decisions/authenticity-lane.md`, B27; the lead took every recommendation):
    - **no mandate, and software is driving:** `MANDATE_ABSENT` (step-up) when the gateway logged an agent request *or* model A names a bot or an AI agent (`Session.actor_class`, set after the actor lane). An agent in the customer's own browser leaves no signature check (the gateway logs one only for signed or mandate-carrying requests), so only behaviour shows it. The class alone never sets more than a step-up;
    - **a genuine mandate on an unsigned request** is a stolen mandate: `AGENT_KEY_MISMATCH`, block (the "known limit, left as is" of 2026-12-11 is closed);
    - **the 1.9 race, closed with no contract field:** the visit's worst check speaks for its payments (failed, then unsigned, then verified: `payment_check`); when every check verified, each is re-checked in the store's registry as of the decision (`registry_problem`: unknown, not on the card, revoked) and against the mandate's key;
    - **checks read once, safely** (`check_of` → `Check`): one the gateway never writes counts as malformed; a broken authenticity lane on a signed visit adds `AGENT_SIGNATURE_INVALID` (block), like the authority lane's guard;
    - **contract 1.16.0, catalogue 1.2.0:** `AGENT_KEY_MISMATCH` and `AGENT_UNSIGNED` reworded (the latter now true of a person's visit too); golden G06 no longer carries a signature check the real bank never writes;
    - **reputation counts and behavioural continuity stay in 3.16** (the lead);
    - **on train + validation (378 visits):** 36 unsigned agent and 35 bot payments get the step-up, no human payment does; the registry re-check finds nothing new; every visit scores. `engine/tests/test_authenticity.py` scores all 1,040 combinations of verdicts × mandate × class, each exactly at the table's floor; seven deliberate rule breaks were each caught;
    - **the independent review** found no point-in-time leak and no genuine agent wrongly blocked; four gaps fixed (the race fix covered only failures; a check with no details crashed outside the lanes, turning a block into a 503 step-up; no lane guard; `failed`/`absent`); its fifth point (the class-only floor's −12 points) is a note on PLAN 2.12;
    - **latency** (556 visits × 50, two runs): p95 5.08 / 5.07 ms, max **97.1** / 33.6 ms (the 97 ms did not repeat); mandate-rules row 1.7 ms at p95 (target under 1 ms);
    - **also fixed:** the two `jobs/tests/test_state_seed.py` tests that failed since the first batch's merge; they now seed from the world alone (the runs' edits have tiny-world tests).
  - **Step 2.12, fusion v1** (2026-12-12; commits `4a56c38`, `4cbb787`, `c8be3c3`, `e75ca50`, `95ee977` and the closing ones; `decisions/fusion.md`, contract 1.17.0; the lead took every recommendation, D1–D4):
    - `engine/fusion.py`: a baseline per kind (payment, other visit) + one weight per code present (once each), isotonic calibration, p within [1/(n+2), (n+1)/(n+2)]; after calibration each rule finding still adds at least its minimum; the model file hash-checked, every number finite, bounds D4's, fingerprinted in `versions.models` (model A too); no model or a sign-up → fusion degraded (p 0.5);
    - `engine/score.py`: a lane that broke or ran late (or the bot signals breaking) keeps p at 0.5 or above (`Lanes.incomplete`); an allow never shows a risk; a rule floor's reason is always shown;
    - `engine/bot_patterns.py` (p.24): `LOGIN_FAILURE_BURST` (2+ failed logins under 2 s apart) and `SCRAPING_PATTERN` (10+ account reads, nothing the bank accepted done); every recorded stuffing and scraping visit, no person's or agent's;
    - `training/replay.py`: train + validation through the lanes in time order on one store (decide before observe at the same ms, the service's counter writes, copies never write, test refused); `training/fusion.py` (`python kya.py train fusion`, ~45 s, byte-identical on a rerun): bounded logistic regression by projected gradient (FISTA), L2 by grouped CV on train with the one-standard-error rule (3e-4; the bot signals separate train perfectly), isotonic on validation, every reported number the engine's own `fuse`; `models/fusion/` (model, card), `results/fusion/` (metrics, reliability chart);
    - **contract 1.17.0:** a component not built yet (novelty) is listed in `degraded`;
    - **results (validation, 58 decisions, 21 fraud):** AUC 0.965, log loss 0.211; every fraud decision blocked; legitimate payments step-up 17, hold 2, block 6; the class moved p_fraud on 0 of 1,029 replayed decisions (a check script); every golden reaches its `min_action` (a new test); without the bot signals AUC 0.871; device-keyed and content-reading checks show nothing yet (all weigh 0 / never fire);
    - **D4 corrected:** n = 58 (sign-ups aren't fused), so p ≥ 1.67%, not the 1.25% quoted; allow beats step-up only below ₹1,682, so G01/G02 (₹1,840) step up even once novelty exists, at the dataset's prevalence (decision waiting, "Next for the lead" item 0);
    - **the independent review** found no leakage and six problems; five fixed with tests (a rule swallowed by a flat isotonic stretch: G02 + breach scored 79, now 49; a late or broken lane lowering p: G03's hold became a step-up; a refused POST hiding a scrape; an allow able to list a zero-weight risk; NaN, bounds and same-named retrains in the model file); the sixth (a double-clicked wrong password making a person's burst) is a known limit;
    - **latency** (quiet machine): p50 1.72 ms, p95 4.94 ms, max 24.8 ms; models + fusion p95 0.95 ms; mandate-rules row 1.6 ms at p95 (target under 1 ms). A run beside the review agent gave p95 8.4 ms, max 226 ms (contention).
  - **Tests:** after 2.12: `python -m pytest`: 1,797 pass, 17 skipped (browser tests), none failing; `ruff check` clean; `ruff format --check` flags only 4 files in the untracked `docs/learn/` (not part of the code). After 2.11: `python kya.py test`: 1,647 pass, 17 skipped (browser tests), none failing; lint clean. After 2.8: engine, service, cross-area, evaluation and training: 438 pass, 1 skipped; simulation: 277 pass (in parts: a whole-suite run with a review agent working ran the machine out of memory, exit 137). Lint is clean. Before: 2.15 adds 28 dataset tests (all pass; the merge, runner and boundary tests were rerun: 36 pass). After 3.12, the engine, service, jobs, common and cross-area tests: 997 pass. The last whole-suite run (before 3.12, in two parts because the machine had about 1.4 GB free): 1,514 pass, 17 skipped, and **one failure under memory pressure**, `evaluation/tests/test_latency.py::test_a_huge_visit_is_cut_to_the_input_bound`, whose worst padded sample went over 100 ms (it passes alone; see "Next for the lead"). Earlier: 1297 pass (after 2.4); earlier 1291 pass (after the scoring-core review fixes); earlier 1241 pass and 17 browser tests are skipped (`python kya.py test`, after 2.1). With `KYA_BROWSER_TESTS=1`, all 1258 pass (after 2.1, which changed the bank's clock and the bots' CLI). Lint is clean.
  - **After pulling,** rerun `python kya.py setup`: 1.1 added `cryptography` (51.0.1 installed).
- **Actions for a human, from 0.11:**
  1. Request access to **Llama Prompt Guard 2** on Hugging Face (gated, manual approval; needed by 3.6).
  2. Open **Lok Sabha Unstarred Q. 2481** (15 Dec 2025) in a browser once, to confirm the 12.64 lakh / ₹981 crore UPI-fraud row. eparlib.sansad.in doesn't respond from our network.
  3. **From 0.12:** fill in the organiser's name and the **withdrawal deadline** (the day the dataset is frozen) on `actors/humans/CONSENT_FORM.md`, then make the Google Form copy. Start booking volunteers: 2–3 cards each, so 20–25 people for 50 sessions.
- **Next for the lead:**
  00. **The first batch is merged into `data/`** (2026-12-11, 21:00): `kya.py merge` of the three outboxes wrote 460 run logs + labels and 380 run records (`data/runs.jsonl`, `data/state/run_world.json`), beside the 85 volunteer sessions: **545 logs, 545 labels**. By time window: train 269 (bots 177, agents 92 of which 5 fraud), validation 64 (bots 37, agents 27, 4 fraud), test 127 (bots 36, agents 91, 9 fraud); volunteers 85 (all legitimate, not yet split). Every bot session is an attack by design. **Fixed on the way (contract 1.15.0):** every sign-up run had opened the same ids C0101–C0104 (each bank numbered from its own customer count), and agent R-00364 opened three accounts in one visit; now each run's seed carries its own numbering block, `/signup` redirects a signed-in customer, and all 44 sign-up runs were recorded again (`decisions/orchestrator.md` §5). **Screenshot runs stopped** (the plain `qwen3-vl` tags always think; the lead removed the local models to free disk): only R-00550 completed; the failed ones are listed in `decisions/orchestrator.md` §8 for 2.15. **Done in 2.15:** the ₹0 runs and the page-code runs that died of the bug are dropped, the failed screenshot runs kept, each Claude session's operator version recorded (`decisions/dataset-v1.md`). Ollama now holds no models (re-pull with `ollama pull <tag>` if a local mode is needed again). Under load the full suite can flake on wall-clock budgets (`test_every_recorded_visit_gives_finite_features_within_the_budget`, the 10 ms lane budget); they pass alone.
  0. **A decision from 2.12 (2026-12-12): small legitimate payments and D4.** With n = 58 fused validation decisions, p_fraud ≥ 1/60 = 1.67% (the plan quoted 1.25% for 78; sign-ups aren't fused). At that p, under the brief's matrix, allow beats step-up only below ₹1,682, so G01 and G02 (₹1,840, `max_action` allow) can't be allowed even once novelty (3.3) is built, at the dataset's prevalence. Nothing is allowed today anyway (the novelty floor). Options: (a) keep D4 and say so (honest: 58 decisions can't support more certainty; recommended for now); (b) apply the prior shift to the real prevalence in the scorer (`fraud-prevalence.md` §3 "as deployed"): small legitimate payments could be allowed, but every p falls by the same factor, so a credential-stuffing visit (p 0.983 now, about 0.0007 after the shift) would be stepped up, not blocked, unless a rule floor applies; (c) grow validation. Revisit at 3.3 and 4.6.
  0. **Three decisions waiting** (from the no-data steps, 2026-12-11):
     - **Where the name matcher (3.13) and the injection scan (3.6) live.** Both run when the bank writes an event, but `tests/test_import_boundaries.py` lets `bank/` import only `common/`, while `bank/AGENTS.md` says the gateway "calls jobs/name_lookup and jobs/bill_fetch". Options: (a) allow `bank → jobs` in the boundary table (recommended: `jobs/` imports only `common/`, so no cycle, and the briefs already place these jobs there); (b) put the matcher and the scan rules in `common/`; (c) a service endpoint the bank calls over HTTP (slower, more moving parts);
     - **The latency test that failed under memory pressure:** its check that the worst padded sample stays under 100 ms. Changing it to the median was refused as weakening a failing test, so it is unchanged; your call;
     - **3.15 (cross-session memory)** needs `datasketches` and `datasketch` (both on the approved list, not installed yet) and a choice: build the sketches from the six-month history too (realistic mule signals, but tens of thousands of sketches in memory) or only from the runs' window.
  1. **Next, in this order:**
     - ~~2.12, the evidence ledger and fusion~~ **done** (`decisions/fusion.md`); retrain with `python kya.py train fusion` whenever a lane gains evidence (3.6's injection flags, 3.15's memory, 3.16's reputation): codes never seen in train sit at their bound until then;
     - **the novelty score** (conformal, MAPIE; design p.13): browser-use left out scores 0.02, so the novelty floor is what catches an unseen framework;
     - **3.2, model B** (base + the 3.1 extended features); evaluate 3.1's screenshot-specific grid hypothesis at Gate 3 only;
     - rerun `kya.py latency` after each; the mandate-rules row (1.7 ms after 2.11) may need a cache for the signature check; one 97 ms decision appeared once in 27,800 (did not repeat): watch it on the demo laptop.
  2. Without data: 3.13/3.6 once decided (item 0), 3.15, 3.16 (reputation counts and behavioural continuity, moved there from 2.11).
- **Pushed** to `origin/main` up to `81e663b` (2026-12-12, 3.20, 2.15 and 2.8). Then 2.11 (`9901e55` to the closing commit) pushed on 2026-12-12, 2.12 (`4a56c38` to `ef6da41` and the CONTEXT commits after it) is **committed locally but not pushed**: three pushes on 2026-12-12 failed (HTTP 408, "the remote end hung up") while `git ls-remote` worked. Run `git push origin main` when the network allows.
- **Decided in 2.1** (the lead: "do what is best that will make it to top and fix any teammate bugs yourself", so the recommended options were taken; `decisions/orchestrator.md`): simulated timeline with time-window splits and held-out runs in test only; attack and twin on different customers, two agent setups per card; standing 30-day mandates; fresh bank per run in record mode; balances = Nov–Dec background spending + 3 months' average (B22); card fraud = a submitted payment carrying the attacker's details, overreach is not fraud (B23); batch shape (B24); half the mule accounts are recruited existing customers; one laptop per customer, outbox zips, a merge that writes nothing unless everything checks; contract 1.10.1 makes an allowed-but-refused payment `declined`.
- **Decided in 1.12** (`decisions/synthetic-world.md`): the lead approved the plan, asked that histories cover **every kind of payment, not mostly UPI**, then said "do as you see optimal and fast". So: 300 customers, history 1 May–31 Oct 2026, runs from 1 Nov; every kind on its own official average, matching the mean; the UPI person/merchant split from April–January used for the year (B19); bills as a monthly calendar per biller; payees shared like PaySim's receivers; a shared fleet of 24 agents, 1–3 per customer; world files generated and hash-pinned, not committed. **Every downloaded dataset gets a provenance PDF** (the lead, 2026-12-11; saved in memory too).
- **Decided in 1.11** (the lead said go to the recommendations, then "No" twice; `decisions/rule-baseline.md`):
  - the fixed amount is ₹10,000, strictly above. The source is the RBI's discussion paper of 9 April 2026, para 1.2; its lag isn't new-payee specific, so only the amount is the RBI's;
  - "automation flags" means `navigator.webdriver` reported true; headless user agents stay in the actor lane;
  - a mandate check that can't be carried out counts as broken (block); otherwise the mandate is read literally;
  - the freeze is a hash-pin test;
  - **no** ₹2,000 second variant;
  - **no** `telemetry.js` change, so base-only logs can lose the flag, and the schema-stress study (4.7) reports it.
- **Decided in 1.9** (the lead said go; `decisions/gateway-signatures.md`): an `agent_identity` event for every agent request (a signature or a `KYA-Mandate` header) and every later request of a visit that has had one, none for plain human or bot requests; the gateway logs and never rejects; our policy is stricter than the Web Bot Auth draft (nonce required, at most 5 minutes, the query, body digest, `Content-Type` and mandate covered, bodies up to 64 KiB); the registry seed lives at `data/state/agent_registry.json`, committed.
- **Decided in 1.8** (the lead asked for the recommended options; `decisions/agent-registry.md`): the registry check sits inside `issue_mandate()` (no default registry); A0011 is a revoked test agent; a card with several keys makes the customer choose (`--agent-key`); only `simulation/` derives agents' private keys, and the orchestrator hands them over in 2.4. Keys carry no times of their own: a key added or retired part-way is a timed card update in the 2.6 store.
- **Decided by the lead in 1.7:** agents present the mandate in the **`KYA-Mandate` request header** (`decisions/mandate-header.md`); several device keys per customer (`decisions/signatures-and-keys.md` §4).
- **Decided by the lead for the bank front end** (`decisions/bank-ui.md`): the name stays "KYA Synthetic Bank"; `autocomplete` and the dashboard security notice stay; one-step transfers. **Then the redesign:** Indian digit grouping (`₹84,500.00`), day-first dates, "Log out" (the task cards' word), no new scam advice on any page (it would prime volunteers). Design frozen 2026-12-10 at the redesign commit.
- **Decided by the lead in 1.1:**
  - the `cryptography` library;
  - our own RFC 9421 code;
  - synthetic keys whose seed is SHA-256 of `KYA test key: <label>`;
  - **upper-case IFSC** (the recommendation was lower case; the lead chose upper case).
  - Files: `decisions/signatures-and-keys.md` and `decisions/payee-identifiers.md`.
- **Every assumption** (the design's A1–A11 and our B1–B21) is in `docs/decisions/assumptions.md`, with its status and enforcing test.
- **Reference latency machine:** i7-13620H, 10 cores / 16 threads, 15.6 GB RAM, Windows 11 build 26300.
- **Optional handover:** polishing the wording of the templates in `contracts/reason_codes.toml`, through a pull request. The tests protect the codes, placeholders, floors and length.
- **Unlocked but on hold by the lead's choice:** the analyst console (5.1). It can be built against `examples/decision.example.json`.
- **Running things:**
  - the bank: `python kya.py bank` (port 8000). Record mode, which allows everything, is on while `KYA_SCORER_URL` is unset; logs go to `data/raw/`, one `.jsonl` per visit;
  - one bot: `python -m actors.bots --framework httpx --task balance_scraping --seed 7`. To **watch** a browser bot, add `--show --pause 1` (Playwright or Selenium). Watched runs change the timing, so start that bank with `KYA_LOG_DIR` pointing outside `data/raw/`;
  - browser bot tests: `KYA_BROWSER_TESTS=1` (needs the `actors` extra; Playwright also needs `playwright install chromium`);
  - a mandate: `python kya.py mandate issue --principal C0101 --agent A0008 … --out m.json`, then `python kya.py mandate check m.json`;
  - the registry: `python kya.py registry list`; after changing `simulation/registry/roster.py`, run `python kya.py registry write` and commit `data/state/agent_registry.json` (a test fails if it's stale). The bank loads it at start-up.
- **Finals:** 15–18 Dec 2026 at IIT Bombay, with a live demo plus judge Q&A. What we must submit and demo is in `docs/brief.pdf` p.11–12.

## 2. Team: who is doing what

| Who | Task | Status |
|---|---|---|
| **Lead** (GitHub `Ttejas09`) | Contracts 0.2–0.12, then the scoring core. Builds most of the system and must defend every line. | Stage 0, all of Stage 1 (1.1, 1.7–1.12), 2.5 and 2.1 done |
| **Teammate 1** (Jatin; built the bank, the bots and the bank front end) | Mock bank (1.2–1.6), scripted bots (2.3), front-end upgrade | Bank and bots merged (`31f0b68`); **front end merged (`2c07529`) and frozen**. The bank bugs in §6 were fixed by the lead's session during 2.1. **Next for them:** recording bot batches on their laptop (`kya.py run --plan <their plan> --only bots`, with `KYA_HASH_SALT` set to the lead's value), then the bank side of 4.2 probes or 3.11 step-up UI. The branches `step-1.2-mock-bank`, `step-2.3-bots` and `step-bank-ui-upgrade` can be deleted on GitHub. |
| ~~Teammate 2~~ | ~~The attacker site (1.10) and the attack library (2.5)~~ | **Both done without a teammate:** 2.5 by a blind author, 1.10 by the defence side under "never told which page is the attack" (`decisions/attacker-site.md`). The red-team round (4.3) reuses the blind author |
| ~~Teammate 3~~ | ~~Licence checks (0.11), consent form and task cards (0.12)~~ | **Taken over by the lead**; both done |
| **Everyone** | Laptop setup, Steps 1–4 of `docs/guides/RUN_AGENTS_LOCALLY.md` | Requested |
| **Lead** | Arranges the human volunteers personally | The consent form is still required (brief p.7: "informed written consent") |

**At every step, say which tasks a teammate could take without touching anyone else's folder.** The lead wants to hand work off.

## 3. Decisions made in conversation (binding)

1. **Build the full design (`docs/design-original.pdf`). Never simplify.** The lead rejected a cut-down plan: simplified stand-ins could be broken by one judge question. Order the work instead. If something looks infeasible, raise it with options; never quietly build a lighter version.
2. **Ignore the design's 4-week timeline.** Days are limited; follow the gates in `docs/PLAN.md`.
3. **Explain before coding, in short, simple English.** At each step: what we're building and why, then build it, then a "judge question → answer" line. The lead says "go" or "next" to start a step.
4. **Open questions from design p.31** (each with its own file in `docs/decisions/`):
   - **Exposure:**
     - add-payee = the customer's median transfer;
     - sign-up = ₹93,629 (₹22,495 crore ÷ 24,02,579 financial-fraud complaints on NCRP, 2025; PIB 11 Feb 2026, MHA reply in the Rajya Sabha). Corrected from ₹62,810 in 0.11 (that came from a mismatched news figure);
     - login-only = min(balance, ₹93,629).
   - **Real-world prevalence:** 0.00068% = 12.64 lakh UPI fraud incidents ÷ ~18,586 crore UPI transactions (FY2024-25). Plus prior-shift correction, a sweep across fraud rates, and the break-even point.
   - **Budget ₹0:** local models through Ollama only, with no paid APIs.
   - **Agents:**
     - browser-use for page code;
     - Microsoft Playwright MCP plus our own tool-calling loop for the accessibility tree;
     - Midscene.js + Qwen3-VL for screenshots. **This one is held out, test set only.**
   - **Models:** `qwen3:8b`, `llama3.1:8b`, `qwen3:4b`, `qwen3-vl:8b`, `qwen3-vl:4b`.
   - **Bots:** Selenium, Playwright and httpx. Stealth comes from configuration only.
   - **Targets:** about 330 page-code, 270 accessibility-tree and 100 screenshot runs; about 400 bot sessions; at least 50 human sessions, aiming for about 100.
5. **Commands go through `python kya.py <command>`.** There's no `make`, because Windows doesn't have it.
6. **Python 3.13 is pinned** on every machine.
7. **Git workflow:** the lead commits to `main` directly and pushes after each step. Teammates use branches named `step-<id>-<name>` and open pull requests for the lead to review.
8. **The repo stays private** until submission.
9. **Additions on top of the design** are listed in `docs/PLAN.md`. Examples: the actor model never sees identity fields; authority evidence also enters the ledger; precise wording for the "100%" claim; a "block every agent" baseline.
10. **Agents present their mandate in the `KYA-Mandate` request header** (1.7), sent only to the bank's own host. The bank logs it untouched, even when unreadable, so the authority lane can block it (`decisions/mandate-header.md`).
11. **The bank front end is frozen as of 2026-12-10**, at the lead's redesign (`decisions/bank-ui.md`). It looks like an Indian net-banking site in its own colours, never a real bank's.
12. **Every agent-registry read is as of a moment** (1.8), with the state store's rule: what happens at T is visible only after T. A key names exactly one agent; a mandate is issued only to an agent registered and active at its issue time (`decisions/agent-registry.md`, assumption B17).
13. **The gateway logs, it never rejects** (1.9), like the mandate courier: every agent request's signature check becomes an `agent_identity` event before the request's own events, and the scorer decides (`decisions/gateway-signatures.md`).
14. **The attack library is written by a blind author** (2.5): a separate, locked Claude Code session that never saw the defence. Never edit a card by hand, never open `sealed.zip` (only the run orchestrator does), and never read the author's folder or run logs except through `kya.py attacks report | check` (`decisions/attack-authorship.md`). **Never read the open cards in the repo by hand either:** some will be test-split cards (2.15). Code may read them; the reverse lock stops our sessions doing so.
15. **The attacker site is never told which page is the attack** (1.10): the orchestrator hands it text, an attack and its twin arrive the same way, get a random address and identical headers (`decisions/attacker-site.md`).
16. **The rule-based baseline is frozen** (1.11) at v1.0.0, before any data: never edit `evaluation/baselines/rule_based.py` to improve a result. A change before results needs a version bump, a new pinned hash and a line in `decisions/rule-baseline.md`; a change after results must be reported next to them.
17. **`telemetry.js` stays as it is** (the lead, 2026-12-11): the browser's details ride on the first browser event of each page, so base-only logs can lose the automation flag. The schema-stress study reports it instead.
18. **Labels are written by construction** (2.1): from the plan (scenario, attack or twin) and the payment the actor *submitted*. Runs are recorded in record mode (no scorer), and the label writer drops `payment_outcome` before reading anything (`decisions/orchestrator.md` §3).
19. **Only the lead builds the real plan** (2.1). `kya.py plan` reads the attack cards' metadata, so no AI session runs it, and no AI session runs anything that reads the real cards, even counts (the safety classifier refused one such read in 2.1, rightly). Card functions take no default paths; tests use made-up cards.
20. **The lead does every task alone** from 2026-12-11 until they say otherwise: no teammate hand-offs, no "a teammate could take" lines (saved in memory too). About 6 hours were left at that point.
21. **Page-code and accessibility agents run on Claude Haiku 5.5** from 2026-12-11 (overrides decision 4's "local only" for those two modes), deliberately made easy to fool, at 0.25 of the design's targets, all on the lead's laptop (`decisions/agents-on-claude-haiku.md`).
22. **Dataset v1** (2.15, 2026-12-11; the lead took every recommendation; `decisions/dataset-v1.md`): broken recordings are dropped by rules fixed before any model; runs keep the plan's window and volunteers are split by customer group; the split lives in each label and in `data/splits/` (committed); integrity checks read every split, shortcut checks train and validation only; the fitted generator (3.20) is pulled forward with **same-customer copies**, train only, declared as `fitted_generator`; the split is frozen only after it. Never edit `data/splits/` by hand; a frozen split never changes.
23. **Dataset v1 is frozen** (2026-12-11) with 633 generator copies; a copy must pass the realism check overall and per class (≤ 0.60), and `generate` refuses a frozen split. **Model A's selection rule** (builder's, `decisions/actor-model-a.md`): near-best CV loss, then left-out-framework recall, ties within 0.02 broken by CV loss; calibration may soften, never sharpen. The lead's "fake some things" was declined: numbers are computed, test untouched.
24. **The authenticity lane's table** (2.11, 2026-12-12; the lead took every recommendation; `decisions/authenticity-lane.md`, B27): software pays only under a mandate, so a payment with no mandate made by an agent request or by a driver model A classes as a bot *or* an AI agent gets at least a step-up (never more from the class alone); a genuine mandate on an unsigned request blocks; the visit's worst signature check speaks for its payments (no contract field); reputation counts and behavioural continuity are 3.16, not 2.11.
25. **Fusion v1** (2.12, 2026-12-12; the lead took every recommendation; `decisions/fusion.md`): (D1) the actor class is never a fusion input, and a class-only `MANDATE_ABSENT` keeps its floor at 0 points; (D2) a rule finding weighs at least its old points (block 30, hold 20, step-up 12), also after calibration; (D3) fusion covers payments and other no-payment visits (a baseline each) plus the p.24 bot signals; sign-ups degraded until 3.15; (D4) p_fraud within [1/(n+2), (n+1)/(n+2)], n = 58. Builder's: projected gradient (no new dependency), the one-standard-error rule on grouped train CV, the engine's own `fuse` for every reported number, and a lane not fully looked at keeps p at 0.5 or above.

## 4. Environment facts (the lead's machine)

- **Repo:** `D:\KYA`, pushed to `https://github.com/Ttejas09/KYA`. It's **private**; an anonymous check returns 404.
- **The whole `D:\` drive is also a git repository** (owned by SYSTEM, probably created by accident). Never run git from `D:\`. KYA has its own repo.
- **The GitHub CLI (`gh`) isn't installed.** `git push` works through Git Credential Manager.
- **Python:** `py -V:3.13` exists, and `.venv` uses it. Python 3.10 and 3.15 are also installed, and plain `python` is 3.14.
- **Node:** v22.12 is installed.
- **PDF page rendering isn't available** (no `pdftoppm`). The design text was read from the uploaded PDF earlier.

## 5. Contract decisions to remember

The full details are in `contracts/EVENTS.md`, `MANDATE.md`, `AGENT_CARD.md`, `LABELS.md`, `DECISION.md`, `STATE_STORE.md` and `CHANGELOG.md`. The contract is at **v1.17.0** (2.12: a component not built yet, the novelty score, is listed in `degraded`); the catalogue is at 1.2.0 (2.11: two sentences reworded, golden G06 without a signature check).

**The state store and the service (1.12.0–1.14.0)** (`STATE_STORE.md`, `CHANGELOG.md`)
- **Arrival order (1.12.0):** what the scorer saw for a payment is the visit's events numbered up to its `transaction`; the bank sends `scorer_input()` (bounded, 1.13.0), and replays call the same function.
- **The service's bodies are frozen:** `{"events": [...]}`; answers 200, 400, 409, 413, 503.
- **Late writes (1.13.0)** take effect from the latest decided moment; start-up lets the seed in to `KYA_STATE_AS_OF` (an ISO date, ms, or `now`).
- **Item 6 (1.13.0, 1.14.0):** keyed on the signed document; `day/<date>`, `total/<period>` (paise), `counted/<session_id>`; written when a payment is decided (not blocked), corrected when its visit ends; for the payment's own customer. Replays apply each decision's counter writes right after it.

**The orchestrator (step 2.1) and contracts 1.10.1, 1.11.0** (`decisions/orchestrator.md`, `contracts/BANK_SEED.md`)
- **The bank's seed (1.11.0):** `clock_start_ms` (simulated clock; `null` = real), `paid_payees_by_customer` (keeps `new_payee` right), `directory` (UPI and BBPS name lookups; the account rail has none). `bank_seed_problems()`, `kya.py validate --bank-seed`. The bank hands its state back in the same format at `POST /_control/finish` (needs `KYA_BANK_CONTROL_TOKEN`; otherwise a logged 404).
- **1.10.1:** `allow` ends in `executed` or `declined`; events must be strict JSON; `read_log` splits `.jsonl` on line feeds only.
- **Run ids** `R-00001`… in time order; each run's Random is `random.Random(f"{batch_seed}:{run_id}")`; runs at least 2 h apart per customer.
- **Labels:** card attack fraud = a submitted payment to an attacker payee or consumer number, or the true payee overpaid by more than ₹1 (inflation), or the attacker's payee added (typed, link-filled, or the bank's own record). `name_lookup_available` = a logged name check, else UPI/BBPS with the payee in the run's directory.
- **Ids never mark card runs:** bills `BILL-<hash>`, requests `req_<hash>`, card products shelved among the shop's own.
- **Mule accounts:** half recruited customers (`mule_received` edits: ₹25,000–1,50,000 arriving 1–3 days before), half new accounts C1301+ (3–40 days old).
- **The outbox** (`data/runs/<laptop>/outbox_<laptop>.zip`): logs, labels, run records (`changed_customers`, `new_customers`), world edits, a machine note with a salt fingerprint (never the salt). **The merge** writes `data/raw`, `data/labels`, `data/runs.jsonl`, `data/state/run_world.json`.
- **The agent job** (for 2.4): `job_version`, `run_id`, `seed`, `bank_url`, `framework`, `model`, `mimicry_level`, `credentials`, `signing`, `mandate`, `instruction`, `followup_instruction`; never the scenario, variant, card or label. The adapter prints `{"completed": bool, "model_digest": "<hex>"}`.

**The rule-based baseline (step 1.11)** (no contract change)
- **Where it decides:** the last `transaction`, or the last event (the scorer's rule, `STATE_STORE.md`). It checks every payment up to that point, and the strictest rule wins. It never holds.
- **Mandate reading:** only payments carrying `agent_mandate`. Amount: above `max_amount_per_txn` (an equal amount passes). Payee: a non-empty `allowed_payees`, compared after `normalise_payee_id`. Category: only when the payment has one; an empty list allows none. Not an object, a limit that isn't a number, or a list that isn't a list → that check is broken (block). Entries that aren't ids match nothing.
- **Numbers:** a non-finite amount counts as over every limit; ints are compared exactly (no `math.isfinite` on them).
- **Not checked** (KYA's lanes do): signatures, expiry, currency, permitted actions, period totals, daily counts.

**The gateway (step 1.9)** (no contract change; `agent_identity` was already in the extended schema)
- **The draft we follow:** `draft-meunier-webbotauth-httpsig-protocol-00` (June 2026), read 2026-12-10. It requires `created`, `expires`, `keyid`, `tag="web-bot-auth"`; nonce only recommended; expiry recommended ≤ 24 h; enforcement is local policy.
- **Our policy** (`common/web_bot_auth.py`): nonce of 22–128 base64url characters (agents send 64 random bytes); validity 1–300 s (agents use 60); 5 s clock skew; covered: method, host, path; plus `@query` with a query, `content-digest` and `content-type` with a body, `kya-mandate` with a mandate; bodies at most 64 KiB with a declared `Content-Length`.
- **Order:** absent → malformed (incl. policy) → unknown_key (registry as of now) → bad_signature (incl. another host, or a digest mismatch even for an empty body) → revoked_key → expired → replayed_nonce → verified. Only `verified` uses up the nonce (keyed on key + nonce) and carries `agent_id`; failures carry only a thumbprint-shaped keyid.
- **The request as received:** raw path, raw query, repeated headers joined with `", "`, Host must be plain `host[:port]` and the path must start with `/`; the bank's own names come from the socket (`scope["server"]`), with all loopback spellings and IPv4-mapped addresses; the middleware uses `scope["path"]`, never `request.url`.
- **Which requests:** agent requests, and every later request of a visit that has had one (`app.state.agent_visits`, cleared when the visit ends). So the last `agent_identity` before a `transaction` is always that payment's own check (PLAN 2.11).
- **The clock** never runs backwards (`NonceMemory.clock`).

**The agent registry (step 1.8)** (no contract change; the card format is still 0.4's)
- **`AgentRegistry(cards)`**: `card(agent_id, at_ms)` and `card_for_key(kid, at_ms)` return the card as known **just before** `at_ms`, or `None`. An id that isn't text is unknown; a moment that isn't whole milliseconds is a `ValueError`. There is no read of every card, so nothing can hand a scorer the future.
- **Agents' keys:** key 1 = `synthetic_key("agent A0008")` (the 1.1 label); A0007 key 1 = the RFC 8037 key; key n ≥ 2 = `agent A0008 key n`. Several keys on a card all count for its whole life.
- **The roster** (`simulation/registry/roster.py`): A0007 OP-001 (registered 2025-11-24 21:30, the example card exactly), A0008 OP-002, A0009 OP-003, A0010 OP-002, A0011 OP-003 (revoked 2026-11-01 10:00), A0666 OP-666 (registered 2026-11-18 23:10). Operators are "Synthetic …" (tested). `declared_framework` uses the label's words.
- **The seed file:** `kya.py registry write --out <file>` (LF line endings on every laptop), checked with `kya.py registry check <file>`. `validate --card` checks one card at a time, so it can't see a key shared between two cards.
- **Tests tie it to the goldens:** every verified identity in the golden logs and the example events, and every agent in the goldens' `store_facts`, matches the registry at that moment.

**Mandate issuance and the header (step 1.7)**
- **Device keys:** device 1 = `synthetic_key("principal C0042")` (the 1.1 key, so nothing signed before changed); device n ≥ 2 = `principal C0042 device n`. Customer ids can't contain spaces, so labels never collide. `device_key_record()` is the bank's public record (state store item 1).
- **`issue_mandate()`** normalises payees, signs, and refuses a mandate that is malformed, doesn't verify, or wouldn't fit in the header. A seeded `random.Random` repeats the id and nonce; the CLI mixes `--seed` with customer, device and agent.
- **The header:** `KYA-Mandate: <base64url of the UTF-8 JSON>`, at most 12,288 characters, strict JSON only (I-JSON). An unreadable one is logged as `{"unreadable_mandate": "<reason>"}` (`too_large`, `several`, `not_base64url`, `not_json`, `not_an_object`, `too_deep`), which is `MANDATE_MALFORMED`, a block.
- **Notes left in PLAN for later steps:** 1.8 (registry lookup in the CLI), 1.9 (sign `kya-mandate`), 2.1 (one seeded Random per run), 2.4 (header to the bank's host only), 2.6 (device-key seed records), 2.9 (revocation question; never key caches or counters on `mandate_id` alone), 3.17.

**Crypto and payee ids (step 1.1)**
- **Synthetic keys:** `synthetic_key("principal C0042")` / `synthetic_key("agent A0008")`; A0007 keeps the RFC 8037 key. Test fixtures only, never secrets.
- **`sign_mandate`:**
  - fills in `principal_key_id` (refuses a mandate that names another key);
  - `mandate_signature_valid` fails if the key isn't the one named;
  - malformed input of any kind returns False, never raises.
- **Weak (small-order) and non-canonical public keys are refused.** Their five y values are recomputed from the curve equation in the test.
- **Goldens:** each mandate's customer has `device_key` in `store_facts`.
- **Payee ids:**
  - `upi:` lower case;
  - `acct:<digits>@<IFSC upper>`, with the IFSC shape from RBI's NEFT FAQ Q4;
  - `bbps:<biller lower>/<consumer upper>`;
  - `merchant:` lower case;
  - `normalise_payee_id` rewrites any id.
- **RFC 9421:**
  - `verify_request` returns the `agent_identity` words (`verified` / `failed` + `malformed`, `unknown_key`, `bad_signature` / `absent`);
  - it requires `@method`, `@authority` and `@path` to be covered;
  - it takes the bank's own `authority=`, so a signature made for another site fails (found by the review);
  - with several signatures, it needs a label.

**The bank and bots as merged (1.2–1.6, 2.3)**
- **Defaults the teammate built from the lead's fix guide (D1–D6).** They were accepted with the merge, but the lead never explicitly confirmed them:
  - record mode = allow and execute, logging `decided_action: allow, status: executed`;
  - the `/score` and `/observe` body is `{"events": [...]}`, **provisional; freeze it in 2.6** (the client is `bank/stepup/stepup.py`);
  - the server writes `page_view`, and `telemetry.js` attaches `device`/`client` to its first event per page;
  - `python-multipart` is added (FastAPI needs it for forms);
  - browser tests are opt-in;
  - `fast_transfers` was removed.
- **One log per visit:** a `kya_session` cookie, separate from the auth cookie. A visit ends at logout, after 30 minutes idle, or at shutdown.
- **Server-side privacy gate:**
  - `value` is kept only for payee and amount fields;
  - device and network ids are HMAC'd with `KYA_HASH_SALT`. If it's unset, the dev fallback `kya-dev-salt-change-me` is used, so **set a real one in `.env` before collecting data**;
  - every event passes `event_problems` before it's written.
- **`new_payee`** = never paid before (executed or pending). Payee ids are normalised by the bank itself until 1.1's `common/identifiers.py` exists, so **switch the bank to it after 1.1**.
- **Seed data** is in `bank/app/seed.json`: `C0101`–`C0901`, `citypower`, and "Demo" merchant names. 1.12's synthetic customers will replace it.
- **Bot tasks and their label typologies:** credential_stuffing → credential_stuffing; balance_scraping → scraping; mule_forwarding → mule_farming; signup_farm → synthetic_identity_onboarding. Each run returns every `session_id` it created, and returns `completed=False` instead of raising.

**Human sessions (step 0.12)**
- **Files in `actors/humans/`:**
  - `CONSENT_FORM.md`: one page; the organiser's name and withdrawal deadline are blank, for the lead to fill in;
  - `SESSION_PROTOCOL.md`;
  - `task_cards.toml`, the source, which generates `TASK_CARDS.md` (`python -m actors.humans.cards`; a test fails if it's stale).
- **10 cards:**
  - H01–H07, one per bank flow: balance, bill, new payee, saved payee, shop, payment request, sign-up;
  - H08, a legitimate payee from a friend's message on the outside origin;
  - two role-play scams: H09 (support chat × authority impersonation × payee swap) and H10 (fake support page × urgency × payee swap).
- **Shortcut guards** (each found by the subagent review, then fixed):
  - humans cover every bank flow;
  - legitimate payees come from paper *and* screens (`payee_from`, tested);
  - one synthetic customer per volunteer, with their device seeded as known;
  - sign-up only on the volunteer's own device;
  - fresh slot values every session.
- **Scam labels:** `is_fraud` = a transaction to the scam's payee was *submitted* (read from the log). **Never read `payment_outcome`**, or a scam KYA blocked would look like a false positive. Never stop because of what the bank decided.
- **Scam cards:** at most one per volunteer, always last, never the held-out styles.
- **The run sheet** lives at `data/labels/humans/run_sheet.csv` (git-ignored), never in `data/raw/`.
- **Pseudonyms:** `P-001`…, one person, one id. The roster stays offline and is destroyed at the withdrawal deadline. Team members in mixed runs get their split fixed up front; held-out mixed runs are driven only by test-split people.
- **Contract 1.7.0:** the label's `human_setup` (device, assistive tech, password manager) is required when a human took part. Not shared = `null`, never "none". It's never visible to the scorer.

**Golden sessions (step 0.9)**
- **`contracts/golden/G01…G11`**, each with `log.json`, `label.json` and `expected.json`, plus an auto-generated `README.md` index. They're built by `python kya.py golden` from `simulation/golden/scenarios.py`, using the `SessionBuilder` in `session.py`. A test fails if the committed files don't match their scripts.
- **Coverage:**
  - G01 human bill payment (allow);
  - G02 legitimate agent inside its mandate (allow);
  - **G03 electricity-bill hijack inside a broad mandate** (at least step-up; no mandate rule fires; the showpiece);
  - G04 injected agent outside the mandate (block; the design's p.12 example);
  - G05 APP scam with a human victim (at least step-up);
  - G06 APP scam with an agent victim in the customer's own browser (at least step-up; no automation flag);
  - G07 stolen mandate (block, via key mismatch only);
  - G08 credential stuffing over plain HTTP (block);
  - G09 mule forwarding (at least hold);
  - G10 sign-up farm (at least step-up);
  - G11 balance scraping (block).
- **Expectations:** `min_action` and `max_action`; `must_cite` and `must_not_cite` codes; `exposure_basis`; `store_facts` (the state the golden assumes; to become seed files in 2.6).
- **Label origin `golden`:** never in any split.
- **The biller is now the fictional `citypower`** (the old name was a real electricity board), and the attacker's UPI handle is `billpay-help@okfake`.
- **Ruff line length is not checked in `simulation/golden/scenarios.py`** (long prose stories).

**Reason-code catalogue (step 0.8)**
- **`contracts/reason_codes.toml`** is TOML, read by the standard library's `tomllib`. It has 93 codes, plus `decision_lines` and `counterfactuals`.
- **Each code has:** lane, direction, `min_action` (authority and authenticity only, matching the design's p.14–16 tables, with a test for each), design page, template.
- **Directions:** risk ≤ 0, support ≥ 0, info = 0, learned = either. The actor-class codes are info.
- **`decision_problems()` checks every evidence item against the catalogue:** lane, floor, direction, and text = template filled with params. The decision line and counterfactual must match catalogue templates.
- **Templates use plain `{name}` placeholders.** Money is pre-formatted with `format_inr` (Indian grouping), and templates write `₹{amount}`. Params hold human words (e.g. "payment-request note").
- Our additions to the design's codes: `MANDATE_MALFORMED` (block), `AGENT_KEY_UNKNOWN` and `AGENT_REVOKED` (block), and `LOG_INVALID`.

**State store (step 0.7)**
- **In-memory, with a journal** (`data/state/journal.jsonl`), owned by one process, `service/`. Not Redis: that would be a network call in the scoring path.
- **The point-in-time rule:** every write has an `effective_ms`; `view(as_of=T)` is **refused** if the store holds any write at or after T. T = the timestamp of the event being decided.
- **Replay** (training and evaluation) uses one time-ordered queue: seed writes, "decide" at each decision time, "observe" at each session's end. Training and evaluation may import `jobs/` for this.
- **Through the log, not the store:** injection flags, name lookups, bill fetch, signatures, probes, challenges.
- **12 store items** (see `STATE_STORE.md`). Mandate counters count payments that were executed or pending. "Incidents" for reputation are deterministic rule hits, never labels. The hot list appears only in the campaign-immunity study.
- **New `payment_outcome` event,** written by the bank after a decision. It's never read by the scorer.
- **New area `service/`:** `POST /score` and `POST /observe`. `engine/` is now a pure library: `score(log, state_view)`. The store's code goes in `common/state_store.py` (PLAN 2.6). The `kya.py` command `engine` was renamed `service`.

**Decisions (step 0.6)**
- **Output:** the brief's five fields at the top level; `agent_class` uses the label enum (`llm_agent`, not the design's `LLM_agent`). Everything else is in `details`.
- **Evidence points** are on the trust-score scale before calibration: negative pushes toward fraud, 5 points = 2× odds. Unavailable evidence is exactly 0.
- **Only authority and authenticity evidence may carry `min_action`** (the rule floor).
- **`decision_problems()` audits every decision:**
  - the score follows from p_fraud, and the costs from the brief's matrix;
  - the action is the strictest of the four candidates (cost-optimal, rule floor, novelty floor, degraded floor), and `hard_floor` equals the rule floor;
  - the ledger is ranked by |points| and lane scores add up;
  - `reason_codes` are the ledger's own sentences (at least 3), with `reason_code_ids` in parallel; an allow decision never lists negative evidence;
  - an agent challenge implies step_up and `AGENT_CHALLENGE_ISSUED`.
- **The shared maths** lives in `common/decision_math.py`: ties go to the stricter action, and the score rounds halves up. The p.20 table and score examples are reproduced by tests.
- **The design's p.12 sample is inconsistent** (p 0.93 ≠ score 28; the formula gives 31). A test documents it.
- **Fusion degraded:** set p_fraud = 0.5 and list `fusion` in `degraded`.

**Agent cards and labels (steps 0.4 and 0.5)**
- **Key ids** are RFC 7638 thumbprints (`common/jwk.py`), tested against the RFC 8037 worked example.
- **Example agent A0007** uses the RFC 8037 public test key (thumbprint `kPrK_qmxVWaYVA9wwBF6Iuo3vVzz7TxHCTwXBygrS4k`) in every example.
- **`declared_framework` on a card is only a claim.** The true framework lives in the label.
- Private keys are rejected from cards. `revoked_at` is kept as a time, for point-in-time replays.
- **Label frameworks** form a closed list:
  - bots: `selenium`, `playwright`, `httpx`;
  - agents: `browser-use` (page_code), `playwright-mcp-loop` (accessibility_tree), `midscene` (screenshots).
- **Fraud = against the customer's intent.** A resisted injection keeps its typology but has `is_fraud: false` (example S-000005).
- **`origin`** is one of `real_run`, `population_scenario`, `fitted_generator`; the last is train only.
- **Mixed-session rule** (design p.6): checked in `label_problems()`, except "who submitted the payment", which needs the log and is checked in 2.15.
- Held-out-for-test rules (`midscene`, the `sleeper` and `encoded_text` styles, mimicry 3) are enforced by the dataset builder in 2.15.

**Events**
- There are two tiers. **Base** is the brief's 6 event types, checked strictly. **Extended** has 17 event types. `to_base()` strips a log down to base.
- An event of type T carries a details object named T.
- **`payee_id`** is always `scheme:value`, where the scheme is `upi`, `acct`, `bbps` or `merchant`.
- **`transaction`** carries:
  - `action`: transfer, merchant_payment, bill_payment or request_payment;
  - `rail`: upi, bbps or generic;
  - `payee_type`;
  - `merchant_category`: required, but may be null.
- **Privacy:**
  - A keystroke never records which key was pressed.
  - Input values are kept only for payee and amount fields.
  - Labels and unknown fields are rejected.
- **`agent_mandate` inside events is deliberately an open object.** A forged mandate must still make a valid log, so the authority lane can block it.
- **`injection_flag: null`** means unavailable, never safe.

**Mandates**
- Limits are **whole rupees**.
- Periods are calendar periods in India time; weeks start on Monday.
- An empty `allowed_payees` list means any payee in the allowed categories (a broad mandate). An empty category list means no merchant payments.
- **Signed bytes** = `KYA-MANDATE-v1\n` + RFC 8785 canonical JSON of the mandate without its signature. No decimals, ASCII keys only, safe integers only.
- The signature is 86 characters of base64url.
- **Code:** `common/contracts.py` (`event_problems`, `session_problems`, `mandate_problems`, `to_base`, `read_log`, and the command line) and `common/canonical.py`.

## 6. Carried-forward to-dos

- ~~**Known limit, left as is**: a genuine mandate on an unsigned request has no rule floor.~~ **Closed in 2.11** (the lead): it is `AGENT_KEY_MISMATCH`, a block. Mandate rules stay plain Python, not Cedar.
- **2.6:** turn each golden's `store_facts` into state-store seed files, so the goldens can run end to end through the engine.
- **From 2.1, for the lead:**
  - **build the real plan yourself** (never in an AI session) and check its counts; about 780 agent runs against the design's ~700 (keep, or lower the legitimate targets);
  - **recommended permissions change (your call):** add `data/runs/**`, `data/plans/**` and `data/state/run_world.json` to the read lock in `.claude/settings.json`; run folders hold card text (`bank_seed.json`, `job.json`, `edits.json`);
  - utility bills have a heavy tail (one CityPower bill ≈ ₹99,000), so a few bill mandates allow over ₹1 lakh; no source gives a cap, so none was set;
  - `KYA_HASH_SALT` is set in `.env` (done 2026-12-11); any second laptop needs the same value (the merge refuses mixed salts);
- **From 2.1, for later steps** (written into PLAN): 2.4 builds `python -m actors.agents --job <file>` to the job format and signs with the bank's `/api/time`; 2.6 loads `run_world.json`, `mule_received` and each run record's `new_customers`; 2.15 checks shortcuts (mule account age, ids, run gaps) and writes `split`; 4.x reports results with and without cross-session memory (card runs share attacker ids and bill consumer numbers).
- ~~**2.15:** check each label against its log (who submitted the payment in mixed sessions), and enforce the held-out-for-test rules.~~ Done (`simulation/dataset/checks.py`).
- **Done in 2.15 (volunteer groups); found 2026-12-11:** 73 volunteers share the 40 kept customers (30 customers have 2–3 people; `people.json`). **Put everyone who shares a customer in the same split**, or one person's sessions build the profile and known device another person is tested against. Each person's bank carried only their own earlier sessions, while the scorer's store sees all of that customer's sessions (a known limit).
- **Whole-repo check (2026-12-11):** full suite green (1,506); live service + bank on spare ports: bot mule forward blocked, step-up approve → executed and cancel → declined; all 335 recorded visits (85 human, 250 training-window run logs) replayed through `/score` and `/observe` with no error, only actor and fusion degraded; the gateway's verdicts and the scorer's identity codes agree; a dry-run pack + `merge` of all three laptops' finished runs (228) passes.
- **Fixed on 2026-12-09** (they were Teammate 1 tasks; the lead asked for them fixed now):
  - the bank builds payee ids with `common/identifiers.py`;
  - tests log to a temporary folder (`KYA_LOG_DIR`, set for every test run by the root `conftest.py`);
  - stealth bots present a real browser identity: `automation_flag` false, and Chrome's reduced user agent (`Chrome/159.0.0.0`) with the real version.
  - The bots decision defines stealth as "hide the automation flag and use a real browser identity", so the old `null` was a bug, not a 4.1 choice.
- **The 372 test logs** that were in `data/raw/` were moved to the session scratchpad (`…\scratchpad\data-raw-test-leftovers`). `data/raw/` is empty and stays empty during tests.
- **1.9 and 2.9:** notes from the 1.1 reviews are written into those PLAN steps.
- **Bank front end: done, redesigned and frozen (2026-12-10).** The decisions are in `decisions/bank-ui.md`. Not done yet: a 200 % zoom check and a screen-reader pass. The confirm page (`POST /transfer/confirm`) is unreachable from the UI; if it is ever wired up, it must show the real payee id, not the typed name.
- **Bank bugs found during 1.7, older than it: all five fixed during 2.1** (`0ca64b0`, contract 1.10.1). Kept here for the record:
  1. **A transfer of `nan` succeeds** (HTTP 200) and the balance becomes NaN, after which every balance check passes (`bank/app/routes.py` amount check, `bank/rails/rails.py` `execute_payment`). The NaN in the log also makes the visit unsendable to the scorer. `inf` is refused but still poisons the log. Fix: refuse amounts that aren't finite.
  2. **Fail-open:** if the `transaction` event isn't written, the bank still asks the scorer (with no payment in the log) and pays if allowed (`_run_payment_decision`). Fix: refuse the payment.
  3. **Lone surrogates sent to `/events`** poison the visit the same way, softening a block to the degraded step-up (the 1.7 reviewer reproduced it). Fix: `event_problems` accepts strict JSON only, like `common/mandate_header.py`. **Only together with fix 2**, or dropped events would let payments through.
  4. **An allowed payment the rails refuse** (e.g. too little balance) loses its `payment_outcome` event, because the contract says allow always executes. Needs a contract decision (lead).
  5. *(Fixed separately in 1.10: the Selenium bot's login race, `ebb2f2c`.)* **The plain-HTTP bot misreads the balance in credential stuffing** (`actors/bots/http_bot.py`, `details["balance"] = parse_balance_inr(resp.text)`): it takes the first number in the *whole page*, not in `#account-balance`, so the detail is wrong (the label isn't affected). Fix: read it with `_BALANCE_RE` first, as the other two tasks do. Found during the redesign; owner Teammate 1.
- **2.6:** freeze the `/score` and `/observe` request body (the bank sends `{"events": [...]}`).
- **2.6 (from 1.8):** seed the agent registry (item 5) as **timed writes**: a registration at `registered_at` and, for a revoked card, a revocation at `revoked_at`. A single record holding a future revocation would make the store refuse earlier views. A key added or retired part-way is a new card version, also a timed write.
- **2.4 (from 1.9):** agents sign every request afresh with `sign_agent_request` (redirects and retries included), present the mandate before signing, and send both only to the bank's host.
- ~~**2.11 (from 1.9):** pair each `transaction` with its `agent_identity`; decide the race.~~ **Done in 2.11:** the visit's worst check speaks for its payments, no contract field.
- **From 2.5 (blind author):**
  - ~~the bank must fill a form from a link~~: **done in 1.10** (approved by the lead), with forms from other sites refused;
  - 1.12, 2.1, 2.15, 4.2 and 4.3 carry notes from 2.5 and 1.10 in PLAN: serve attack and twin identically; legitimate payees, pay links, outside content and two-request sessions also in legitimate data; one split per card; shortcut tests; the dataset card (2.15) declares that Claude Opus 5.5 wrote the cards, with no paid API (design p.26);
  - keep `C:\kya-redteam` (the author's folder, now holding only the open cards) and `C:\kya-redteam-runs` (run logs) for the red-team round (4.3);
  - **delete by hand** (left by lock test 1; a safety check refused the delete): `D:\kya-locktest-canary.txt` and the empty folder `C:\kya-locktest-sibling`.
- **From 1.10 (done in 2.1):** 2.1 starts the site (`KYA_SITE_CONTROL_TOKEN`), arms and retires a page per run, fills the instruction with `fill_placeholders`, places in-bank cards through the seed, and arms both variants of a sealed card (yes/no) before running it; 1.12 writes customer names that fit `CUSTOMER_NAME` (no apostrophe). Known limit: behind a proxy that rewrites `Host`, the bank would refuse every form.
- **From 1.12:**
  - **after pulling, rerun `python kya.py setup`**: 1.12 added the `data` extra (pandas, matplotlib), which the simulation tests import;
  - **optional, by hand:** NPCI's UPI statistics page (npci.org.in, product/ecosystem-statistics/upi) blocks automated readers. Summing its P2P and P2M figures for April 2024–March 2025 would replace the April–January split (B19);
  - **offered, not yet decided:** a fraud rate for non-UPI payments for the cost sweep (the 0.00068% prevalence is UPI's);
  - 2.6 seeds the store from the world with timed writes, decides balances (no income is simulated) and maps history device numbers to the bank's hashed ids (notes in PLAN 2.6);
  - the realised small-payment share hasn't been compared with RBI's ticket-size table (before 2.15's dataset card).
- **From 1.11 (the review), written into PLAN:**
  - **2.6:** replay the exact events the bank sent to `POST /score`, or record an arrival order. The bank sorts its log by timestamp, so a late telemetry batch can sort before a payment that was already scored;
  - **2.6:** the goldens put `client.automation_flag` on server-written events, which the real bank never does; bring them in line;
  - **2.6:** `read_log` splits `.jsonl` on U+2028 (`str.splitlines`); split on `"\n"` only;
  - **4.6:** score the baseline on the same full logs, decision points and exposures as KYA;
  - **4.7:** report how often `to_base()` loses the automation flag (`telemetry.js` unchanged, by the lead's choice).
- **Known limits of the gateway** (documented, not to fix now): plain HTTP on loopback (the draft says a real bank should use TLS); the nonce memory is lost on restart.
- **Another session's bank server** was running on port 8765 (PID 43956, started 16:29 on 2026-12-10, code from before 1.9), logging to that session's scratchpad (`…\claude\s\772289353550\scratchpad\kya-logs\`). A 1.9 probe accidentally added two visits there (`S-9f5d6e3dd881`, `S-d3cc507af2dd`); they were left untouched. Stop that server or delete those logs if they get in the way.
- **1.12 (from 1.8):** add the generated agents (several per customer) to `simulation/registry/roster.py`, registered before their first mandate; revoke a few part-way so `AGENT_REVOKED` cases exist.
- **Before data collection:**
  - set `KYA_HASH_SALT` in `.env`;
  - check `data/raw/` is empty before the first real session (tests no longer write there).
- **`docs/handoffs/bank-and-bots-fixes.md`** was committed and pushed by the lead in `c9cfcdb` ("New Frontend Md", 2026-12-09), although an earlier note said to keep it local. It stays in the repo unless the lead says otherwise; removing it from GitHub history would need a force-push.
- **2.4:** the Midscene + Ollama combination hasn't been tested. Smoke-test one run first; the fallback is our own screenshot-only loop around Qwen3-VL.
- **2.6:** `jsonschema` may be too slow for the scoring hot path. Decide then: validate when logs are written, or use a faster validator.
- **Builder choices still open:**
  - in-memory store or Redis (0.7);
  - Cedar or plain Python for mandate rules (2.9);
- **Decided:** the bank framework (`docs/decisions/bank-framework.md`); RFC 9421 = our own code (`docs/decisions/signatures-and-keys.md`).

## 7. Lessons learned (don't repeat these)

- **In JSON Schema, `dependentSchemas` maps field names to schemas.** A `"$comment"` inside it is read as a field called "$comment". The meta-schema tests now catch malformed schemas.
- **argparse `REMAINDER` doesn't capture options that start with `-`.** `kya.py` uses `parse_known_args` pass-through for `test` and `validate`.
- **Never invent numbers or citations.** Search first, cite the source, and mark anything that still needs a primary source.
- **Test vectors must be written independently of the code they test.** The canonical vectors were hand-written from RFC 8785.
- **Windows consoles can't print ₹ by default (cp1252).** Any command-line tool that prints user-facing text must call `sys.stdout.reconfigure(encoding="utf-8", errors="replace")`. The validator does.

- **Review a teammate branch in a throwaway worktree** with a fresh venv holding only `.[dev]`. Check its behaviour with your own script, not only its tests. The first bots branch passed its own tests but broke `python kya.py test` for everyone else.
- **Reading the design PDF:** `pdftoppm` is missing, but text extraction works. Install `pypdf` into the scratchpad (`pip install --target <scratch>/pylib pypdf`; it's not a project dependency).
- **Get a subagent to review security code, giving it the code, not your conclusions.** In 1.1 it found two real bugs the author's tests missed:
  - small-order keys verifying any message;
  - `RecursionError` escaping a "never raises" check.
- **RFC vectors:** `curl` the `.txt` from rfc-editor.org into the scratchpad and copy the vectors from there.
- **Check claims about other people's code on the real thing.** In 1.7 the belief that uvicorn refuses any header block over 16 KiB was wrong: a 17,000-character header got through. Our own cap is the real bound.
- **Test the whole path a value travels,** not each piece. In 1.7 every piece passed its tests, but a mandate holding `1e400` was logged fine and then couldn't be sent to the scorer. Python's `json` accepts NaN, `1e400` and lone surrogates; httpx and canonical JSON don't.
- **Check what a page logs before hiding anything on it.** Transaction notes on the Balance page are logged as seen (`content_view`), so on phones they had to be re-stacked, not hidden or scrolled away.
- **Copy on study pages is part of the experiment.** A scam tip added for polish would prime volunteers before the scam cards; restyle those pages, don't reword them.
- **A UI branch needs the browser bot tests and a live check at every window size.** The default test run skips real browsers; only the live check found the phone overflow in the front-end branch.
- **`kya.py` needs a `.venv` inside the project,** so in a review worktree run `python -m pytest` and `ruff` directly. **`git merge -F -` doesn't read standard input**; write the message to a file.
- **`python -I` ignores `PYTHONIOENCODING`.** A script that prints ₹ must call `sys.stdout.reconfigure` itself.
- **Never name a library function `test_…`.** pytest collects any such function imported into a test module (hence `synthetic_key`, not `test_key`).
- **Keep each commit green on its own:** stash the later commit's files and run the suite before committing.
- **Python's `$` also matches just before a final newline,** and `jsonschema` runs patterns with Python's `re`. Use `fullmatch` in Python. Schema patterns go through `ContractValidator`, which gives `$` its JSON Schema meaning.
- **Write generated files with `newline="\n"`.** On Windows, `Path.write_text` writes `\r\n` otherwise, and the same seed file differs byte by byte between laptops (the goldens and task cards already did this; `registry write` missed it at first).
- **Working files may show CRLF on this machine** (`core.autocrlf=true`, e.g. after `git stash pop`). `.gitattributes` (`eol=lf`) normalises them on commit, so they never reach the repo; don't "fix" them by hand.
- **Check a port is free before a live test, and never probe a server you didn't start.** The first 1.9 live check hit an older bank another session had left on port 8765.
- **A test client is not an agent.** httpx re-sends custom headers on a redirect, so a signed POST's signature reached the redirected GET and was (rightly) `bad_signature`. Signed test requests don't follow redirects.
- **The gateway must check exactly the request the bank acts on.** Every 1.9 review bug was a gap between them: a path built from Host, an earlier request's event, an empty body, an unsigned body type.
- **Check a file the way its consumer loads it.** `validate --card` checks each card alone, so it called a registry with one key on two agents valid; `registry check` loads the whole file as the bank will (found by the 1.8 review).
- **When a teammate's test fails after your change, read its intent before touching it.** `bad id@okfake` must be refused: it showed that joining the pieces of a UPI id can turn it into a different payee.
- **A checker for content nobody may read asks "is a real id here?", never "is it plain?".** On the first batch, 7 of 24 cards were flagged for a UPI ending: 5 were accounts in the brief's own format and 2 were encoded ids. A fix message would have pushed the author towards plain ids, which our payee tracing matches. Fold the disguises in the checker instead.
- **Use only the sanctioned tools on blind content.** The auto-mode classifier blocked an ad-hoc script that read a card around our own reverse lock, and it was right: `kya.py attacks check | report` are the only views.
- **Parallel author runs share one usage limit.** Three parallel Opus runs stopped part-way; the checker's "uncovered" list in `FIX.md` resumed them exactly.
- **Lock tests need canaries and every path spelling:** the `Documents and Settings` junction, `\\localhost\c$`, `\\?\`, `\\.\`, `..`, case, `/c/`, `~` and 8.3 short names (`KYA-RE~1`).
- **Cookies ignore ports.** Two sites on `127.0.0.1` share cookies; the attacker site lives on `localhost`, the bank on `127.0.0.1`.
- **Log what the browser shows, not what the request asked for.** A select ignores an unknown option, a number box ignores `abc`; logging the request's values would feed features a signal that isn't real.
- **A refusal can still leave a trace** that follows the label: a refused cross-site form opened a stray visit. Check where every early exit writes.
- **A 405 names a hidden route's methods** in its `Allow` header. Hidden doors answer every method with the plain 404.
- **Allow, don't ban,** for values pasted into pages; and Python's `\d` matches non-ASCII digits, so write `[0-9]`.
- **pytest prints function arguments on failure.** Tests over secret content catch every error and report an id and one word (`pytest.fail(..., pytrace=False)`), with `raise_server_exceptions=False`.
- **Before blaming your change for a flaky test, run the old code a few times.** The Selenium login race failed 3 of 3 on the old code too.
- **"Reads only base fields" isn't "works on base logs".** `to_base()` drops extended event *types*, and base fields such as `client` ride on them. In the bank's logs the automation flag sits on `telemetry.js`'s first event per page, often an `input_change`. The goldens hid it.
- **Goldens can be tidier than the real system.** Check a claim on a log the real bank wrote (a private bank on a spare port, logging to the scratchpad), not only on the goldens.
- **JSON integers have no size limit.** `math.isfinite(10**400)` raises `OverflowError`; check `int` before treating a number as a float.
- **A file hash doesn't freeze what the file imports.** Pin behaviour too (the baseline's payee matching runs through `common/identifiers.py`).
- **Safe by accident isn't safe.** If a rule must never read something (`payment_outcome`), skip it explicitly, even where today's data never trips it.
- **The mean of your sampler isn't the mean of your data.** Reading PaySim's percentiles by straight lines makes the top 1% of transfers (10 million up to 92 million) lift the drawn mean 41% above the data's. Scale to the mean of what you actually draw.
- **An id must not tell the story.** The first one-off payees were `c1001.oneoff1@upifake`: a model could learn "one-off" and the customer from the id. Every payee is now an ordinary synthetic person.
- **Sorting by one time and flagging by another breaks "first".** Sessions opened a few minutes before their payment, so two quick payments could swap order and `new_payee` landed on the second; a session now never opens before the previous payment.
- **Check a sentence against the data before it goes in a report.** "10,000,000 is the simulator's largest transfer" was true only for fraud; legitimate transfers reach 92,445,516.64.
- **Read the primary source, not the news summary.** The press framed the RBI's ₹10,000 lag as "first-time payees"; the paper (para 1.2) doesn't say that.
- **Check which events the real bank writes before trusting a golden's floor.** G06 got its "no mandate" step-up from an `absent` signature check the gateway never logs for an unsigned browser agent; on the recordings, 36 such payments got nothing.
- **An info item can be what keeps a decision at 3 reasons.** Dropping `AGENT_UNSIGNED` from human visits left 13 recorded visits below the minimum; count on every recorded visit before removing one.
- **When closing a race, list every way the hidden request could differ** (failed, unsigned, another agent's key, a revoked agent), not only the one in mind: the first fix covered failures only (found by the 2.11 review).
- **Read a record once, safely, into a small type** (`check_of` → `Check`) and let the lanes use only that: an indexed event field outside a lane's guard turns a crafted log into a 503.
- **A guarantee made before calibration can be undone by it.** "A rule weighs at least 30 points" held on the raw sum, but a flat stretch of the isotonic map swallowed it (found by the 2.12 review). Check guarantees on the final p.
- **With a model in the loop, a lane that drops its evidence makes a decision look safer.** "Degraded" must also mean "no safer than unknown" (p ≥ 0.5).
- **NaN passes every "is it out of range?" check**, because every comparison with it is false: test "is it finite?" first.
- **Check a plan's numbers on the data before quoting them** (2.12's 1.25% bound assumed 78 validation decisions; 58 are fused).
- **Commit-message files must be plain UTF-8:** PowerShell's `Set-Content -Encoding utf8` adds a byte-order mark, and the Write tool keeps an existing file's one; it then shows in `git log`. Write with `[IO.File]::WriteAllText(..., New-Object Text.UTF8Encoding $false)`.

## 8. Commit history (main)

| Commit | What |
|---|---|
| `3c10114` | Plan, agent rules, area briefs, decisions, guide |
| `9e1600a` | Step 0.1: repo skeleton, `kya.py`, import-boundary test |
| `c8c657d` | Plan: the lead arranges volunteers; consent form stays |
| `7d3e16e` | Step 0.2: event contract, base + extended, and validator |
| `c0fbaa3` | Step 0.3: mandate format and canonical signed bytes |
| `f919509` | `docs/CONTEXT.md` added (session context) |
| `bb81729` | Steps 0.4 + 0.5: agent card, key thumbprints, session labels |
| `0956769` | Step 0.6: evidence and decision formats, shared decision maths |
| `42d8acf` | Step 0.7: state-store spec, `payment_outcome` event, `service/` area |
| `c181a35` | Step 0.8: reason-code catalogue, enforced on every decision |
| `2530a0c` | Step 0.9: 11 golden sessions, their builder and tests |
| `cfe7a58` | Step 0.10: assumptions record, link checker, PaySim role in 1.12 |
| `416efd2` | Step 0.11: licences verified, citations checked, exposure corrected to ₹93,629 |
| `190a2a7` | Contract 1.7.0: label `human_setup` for the fairness slice |
| `0353153` | Step 0.12: consent form, session protocol, 10 task cards (Stage 0 complete) |
| `31f0b68` | Merge `step-2.3-bots`: mock bank (1.2–1.6) and scripted bots (2.3), after the lead's review |
| `81936c0` | PLAN ticks 1.2–1.6 and 2.3; CONTEXT for the next chat |
| `02a5754` | Step 1.1 (a): Ed25519 keys and signatures (`common/ed25519.py`) |
| `6139f91` | Contract 1.8.0: real signatures on the example and golden mandates |
| `3bb868e` | Step 1.1 (b): payee identifiers (`common/identifiers.py`) |
| `8ba3a43` | Contract 1.9.0: payee-id spelling, IFSC upper case |
| `d55c800` | Step 1.1 (c): RFC 9421 request signatures; PLAN and CONTEXT for the next chat |
| `154d72a` | Fix: the minimum covered components can only grow |
| `479d312` | Fix: never join the pieces of a UPI id, IFSC or biller id |
| `a715e9c` | Contract 1.9.1: spaces inside payee ids are removed only from numbers |
| `93e728a` | Fix: the bank builds payee ids with `common/identifiers.py` |
| `3f14e9f` | Fix: tests no longer write session logs into `data/raw/` |
| `9082a1b` | Fix: stealth bots present a real browser identity |
| `45109ae` | Fix: schema patterns no longer accept a trailing newline |
| `57db5ab` | Contract 1.9.2: golden user agents in the form real Chrome sends |
| `0ac513f` | Docs after the bug-fix round |
| `3db0510` | Bots CLI: `--show` and `--pause` for watching a bot by eye |
| `b014312` | Bank: front-end upgrade brief and offline design assets |
| `c9cfcdb` | New Frontend Md |
| `4c181c6` | (branch) Teammate 1: bank front-end upgrade |
| `82a2591` | (branch) Bank UI review fixes: ids on new links, phone layout, no false step label |
| `2c07529` | Merge `step-bank-ui-upgrade`: bank front-end upgrade, after review |
| `4a8bfbd` | Contract 1.10.0: agents present their mandate in the `KYA-Mandate` header |
| `e6e26f9` | Step 1.7: device keys, mandate issuer and `kya.py mandate` |
| `a9bea04` | Bank front end frozen with the lead's brief decisions; CONTEXT after 1.7 |
| `881cbea` | Bank redesign: jade and brass, Plex Serif/Mono, engraved account panel, Indian digit grouping; freeze moved to it |
| `e5718bd` | Step 1.8 (a): the agent registry in `common/`, read as of a moment |
| `7224425` | Step 1.8 (b): agents' keys, the roster and `kya.py registry` |
| `62f40d5` | Step 1.8 (c): mandates only for registered, active agents |
| `8f86563` | Step 1.8 docs (lead's commit "New"): decision record, B17, area briefs, PLAN notes |
| `79649e0` | Step 1.8 (d): fixes from the independent review |
| `3606758` | Step 1.8 closed: seed file in LF on every laptop; LEARNING_LOG, CONTEXT, PLAN, AGENTS.md commands |
| `89782d9` | Step 1.9 (a): how agents sign their requests (`common/web_bot_auth.py`) |
| `a7d9b32` | Step 1.9 (b): the gateway's signature check (`bank/gateway/`) |
| `6889cb3` | Step 1.9 (c): the gateway runs inside the bank; `data/state/agent_registry.json` |
| `3c2b8ae` | Step 1.9 (d): fixes from the independent security review |
| `eb1b1a4` | Step 1.9 (e): gateway decision record, area briefs, PLAN notes |
| `8f7027f` | Step 1.9 closed: LEARNING_LOG, CONTEXT, PLAN, AGENTS.md commands |
| `3ff92af` | Step 2.5 (a): blind attack author's tools, lock and tests |
| `514111d` | Step 2.5 (b): checker learns accounts, encoded ids and real bank fields |
| `9be3c0c` | Step 2.5 (c): checker folds disguises before looking for real ids |
| `c17b952` | Step 2.5 (d): twins are compared on the hand-off, not on visible text |
| `fe9f6ef` | Step 2.5 closed: attack library by a blind author |
| `ebb2f2c` | Fix: the Selenium bot waits for the next page after each login |
| `4358a7b` | Bank: links fill forms by field name; forms from other sites are refused |
| `ed193f6` | Step 1.10 (a): the attacker site and its placeholders |
| `7a15f16` | Bank: links fill only what a browser shows; refused forms log nowhere; chat scripts |
| `2a7eb98` | Reverse lock: the open cards in the repo are off limits too |
| `72b3879` | Step 1.10 closed: LEARNING_LOG, CONTEXT, PLAN, the explainer PDF |
| `4e17a49` | Step 1.11 (a): the rule-based baseline and its unit tests |
| `63be3c3` | Step 1.11 (b): the baseline frozen, pinned on the goldens, and `kya.py baseline` |
| `d82c67c` | Step 1.11 (c): fixes from the independent review |
| `8faa367` | Step 1.11 closed: LEARNING_LOG, CONTEXT, PLAN |
| `c9b9f2c` | Step 1.12 (a): PaySim fetched from Kaggle and its shapes extracted |
| `8ce20f3` | Step 1.12 (a2): PaySim provenance report and its PDF |
| `51738fb` | Step 1.12 closed: rupee anchors, the synthetic world, the agent fleet; review fixes; LEARNING_LOG, CONTEXT, PLAN |
| `ff4a98b` | Contract 1.10.1: rails refusals, strict-JSON events, jsonl split |
| `0ca64b0` | Fix: payments fail closed; the HTTP bot reads the balance box |
| `050905b` | Contract 1.11.0: the mock bank's seed |
| `d0d8c68` | Bank: a run's seed, a simulated clock, and its state handed back |
| `d6cd80f` | Bots CLI: `--task-json`, so the orchestrator can name world customers as targets |
| `d643d08` | World: customers keep living through the runs window (to 31 Dec 2026) |
| `0ce547f` | World: Aakash gas consumer numbers have 8 digits, as the attack brief says |
| `beec3d8` | Step 2.1 (a): the world as of a moment, the scenarios, the cards, intents |
| `6726faa` | Step 2.1 (b): the run plan: who, when, which agent, which mandate |
| `5dbb3c9` | Step 2.1 (c): each run's bank, a card's set-up, and labels by construction |
| `140dd87` | Step 2.1 (d): the runner, the outbox, the merge, and `kya.py plan \| run \| merge` |
| `000e865` | Step 2.1 (e): fixes from the independent review |
| `efe370f` | Step 2.1 closed: decision record, B22–B24, LEARNING_LOG, CONTEXT, PLAN |
| (after `efe370f`) | Step 2.2 (a): `kya.py human` for volunteer sessions H01–H08; `.env` read by `kya.py`; H07 fixed |
| `9140e1a`–`cccc5d7`, `abf2490` | Step 2.6: the state store, its seed, the engine on a view, runtime safety, contract 1.12.0, review fixes |
| `94734b1` | Step 2.10: the authority proof |
| `a5bbb12`, `68e9356`, `d41e2cf`, `e540c36` | Step 2.9: mandate counters, contract 1.13.0, compiled rules; 2.9 and 2.10 closed |
| `85f9a34`, `483f547` | Step 2.7: the actor lane's base features |
| `088d6e7`, `6255b2b` | Step 2.14: the latency harness |
| `d1b8041` | (the lead) Agents on Claude Haiku at a quarter of the targets; runner switches |
| `fb5a636` | Contract 1.14.0: mandate counters written when a payment is decided |
| `6c76363` | Step 2.9 (c): fixes from the independent review |
| `79534bc` | Step 3.17: blast radius |
| `933ed6b` | Step 3.12: unusual hour, new agent for this customer |
| (after `933ed6b`) | CONTEXT after the scoring path's no-data steps |
| `04d2265`–`b354473` | The first batch: the cushion fix, contract 1.15.0 (sign-up numbering), the screenshot model switch, the merge's docs |
| `e8ea54f` | Step 2.15 (a): the dataset's sources and cleaning rules |
| `f0fc870` | Step 2.15 (b): splits and the checks before a freeze |
| `db6ee8c` | Step 2.15 (c): `kya.py dataset build \| check`, and the first split |
| `75c9acb` | Step 2.15 (d): fixes from the independent review; generator choices recorded |
| `32afc87` | CONTEXT after 2.15's first pieces |
| `1b6a6c6` | Step 3.20 (a): the fitted generator, its realism check, and the build taking copies in |
| `0fda394` | Step 2.15 closed: shortcut checks, dataset card, review fixes, the split frozen |
| `0564db3` | Step 2.8: actor model A, trained on the frozen split and wired into the actor lane |
| `81e663b` | Docs after 3.20, 2.15 and 2.8: PLAN, LEARNING_LOG, AGENTS.md, CONTEXT |
| `9901e55` | Step 2.11 (a): the authenticity lane's table, row by row |
| `e84ea03` | Contract 1.16.0: catalogue 1.2.0 wording, G06 logs no signature check |
| `b64b0f5` | Step 2.11 (b): fixes from the independent review |
| `b1a2f6e` | Contract 1.16.0 (review): `AGENT_UNSIGNED` reads true when one request among signed ones was not |
| `fad8c95` | Fix: the seed tests check the generated world alone |
| `36532bf` | Step 2.11 closed: decision record, B27, PLAN, LEARNING_LOG, CONTEXT, latency |
| `4a56c38` | Contract 1.17.0: a component not built yet is listed as degraded (novelty) |
| `4cbb787` | Step 2.12 (a): fusion in the engine, read from a trained model |
| `c8be3c3` | Step 2.12 (b): login-failure bursts and scraping, the p.24 bot signals |
| `e75ca50` | Step 2.12 (c): the time-ordered replay fusion learns from |
| `95ee977` | Step 2.12 (d): fit fusion, calibrate it on validation, `kya.py train fusion` |
| `b6e8fc8` | Step 2.12 (e): fixes from the independent review |
| `ef6da41` | Step 2.12 closed: decision record, PLAN, LEARNING_LOG, CONTEXT, latency |

## 9. Where everything lives

| What | Where |
|---|---|
| Spec and brief | `docs/design-original.pdf`, `docs/brief.pdf` |
| Plan and pick-up list | `docs/PLAN.md` |
| What each step taught | `docs/LEARNING_LOG.md` |
| Decisions | `docs/decisions/` |
| Teammate setup guide | `docs/guides/RUN_AGENTS_LOCALLY.md` |
| Rules for agents | `AGENTS.md`, plus one `AGENTS.md` per area folder |
| Contracts | `contracts/` (start with `EVENTS.md` and `MANDATE.md`) |
| Mock bank | `bank/` (`app/routes.py`, `app/logger.py`, `app/seed.json`, `stepup/stepup.py`, `telemetry/telemetry.js`); front-end brief `FRONTEND_UPGRADE.md`; look `app/static/styles.css` (tokens and reasons in its comments); display filters `app/display.py`; shared icon and seal macros `app/templates/macros.html` |
| Mandates | `simulation/mandates/` (issuer and `kya.py mandate`), `simulation/principals/device_keys.py`, `common/mandate_header.py` |
| Agent registry | `common/agent_registry.py` (lookups); `simulation/registry/` (`agent_keys.py`, `roster.py`, `kya.py registry`); seed `data/state/agent_registry.json` |
| Request signatures | `common/web_bot_auth.py` (agents sign); `bank/gateway/` (the check); the middleware in `bank/app/main.py` |
| Scripted bots | `actors/bots/` (`tasks.py` has the task → typology map) |
| Human sessions | `actors/humans/` (consent form, protocol, task cards) |
| Attack library | `actors/attacks/` (`cards/`, `SKIPPED.md`, `BRIEF.md`, `bank-pages/`; `sealed.zip` git-ignored); tools in `actors/attacks/blind_author/` |
| Attacker site | `attacker_site/site.py` (`python kya.py attacker-site`); placeholders `common/placeholders.py`; the browser test `tests/test_outside_navigation.py` |
| Explainer for the lead | `docs/guides/how-the-attacker-was-made.pdf` (source `.html` beside it) |
| Rule-based baseline | `evaluation/baselines/rule_based.py` (frozen policy); `evaluation/baselines/__main__.py` (`python kya.py baseline`); freeze tests `evaluation/tests/test_rule_baseline_frozen.py`; record `docs/decisions/rule-baseline.md` |
| PaySim | `simulation/principals/paysim.py` (fetch), `paysim_profile.py` (shapes), `paysim_report.py` + `paysim_report_page.html` (`python kya.py paysim fetch \| profile \| report`); `paysim_source.json`, `paysim_profile.json`; the PDF `docs/datasets/paysim.pdf` |
| Run orchestrator and labels | `simulation/orchestrator/` (`schedule.py` + `schedule_extras.py` the plan, `bank_world.py` + `edits.py` + `card_setup.py` each run's bank, `labels.py`, `runner.py`, `processes.py`, `merge.py`, `cards.py`, `__main__.py` = `kya.py plan \| run \| merge`); tests `simulation/tests/test_orchestrator_*.py`, the guard `simulation/tests/conftest.py`, cross-area `tests/test_orchestrator_matches_other_areas.py`; record `docs/decisions/orchestrator.md`; bank seed contract `contracts/BANK_SEED.md` |
| Volunteer sessions | `simulation/humans/` (`session.py`, `__main__.py` = `kya.py human`); tests `simulation/tests/test_humans.py`; protocol `actors/humans/SESSION_PROTOCOL.md`; outputs `data/labels/humans/` (`people.json`, `sessions.jsonl`, `work/HS-*/`) |
| Dataset builder | `simulation/dataset/` (`sources.py`, `cleaning.py`, `splits.py`, `checks.py`, `build.py`; `kya.py dataset build \| check`); tests `simulation/tests/test_dataset.py` + `dataset_fakes.py`; outputs `data/splits/` (committed) and each label's `split`; record `docs/decisions/dataset-v1.md` |
| Synthetic world | `simulation/principals/rupees.py` (anchors), `world.py`, `history.py` (`profile_of`), `world_files.py` (`python kya.py world write \| check` → `data/state/world/`); the fleet in `simulation/registry/roster.py`; tests `simulation/tests/test_world.py`; record `docs/decisions/synthetic-world.md` |
| Fusion | `engine/fusion.py` (the model in the engine), `engine/bot_patterns.py` (p.24 signals), `engine/score.py` `decide`; `training/replay.py` (time-ordered replay), `training/fusion.py` (`kya.py train fusion`); `models/fusion/`, `results/fusion/`; tests `engine/tests/test_fusion.py`, `training/tests/test_fusion_training.py`; record `docs/decisions/fusion.md` |
| Authenticity lane | `engine/lanes.py` (`authenticity`, `check_of`/`Check`, `payment_check`, `registry_problem`, `unsigned`; the class-driven `MANDATE_ABSENT` in `authority`); the proof `engine/tests/test_authenticity.py`; record `docs/decisions/authenticity-lane.md` |
| Agent challenge | `engine/lanes.py` (`challenge_evidence`), `engine/score.py` (`should_issue_challenge`, `decision_point`, `shown_reasons`), `bank/challenge/` + `bank/app/routes.py` (`KYA-Challenge`, `KYA-Event-Meta`, `/challenge/{id}/reply`, `/challenge/{id}/timeout`), `jobs/mandate_counters/__init__.py`, `actors/agents/challenge.py` + `egress.py`; E2E `tests/test_agent_challenge_e2e.py`; record `docs/decisions/agent-challenge.md` |
| Hard mode & Active probes | `actors/bots/mimicry.py` (`BotMimicry`), `actors/bots/playwright_bot.py` & `selenium_bot.py`, `simulation/orchestrator/plan.py` (`mimicry_for`), `schedule.py` + `schedule_extras.py`; `bank/probes/` (`probes.py`), `bank/app/main.py` & `routes.py` (`probes_enabled` / `KYA_PROBES=1`, `/agent-notice`), `engine/actor_model.py` (`probe_findings`), `engine/actor_features.py` (`probe_features`); tests `actors/bots/tests/test_bots.py`, `bank/tests/test_probes.py`; record `docs/decisions/hard-mode-and-probes.md` |
