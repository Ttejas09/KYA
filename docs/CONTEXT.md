# Project context: read this first in every new session

> **Last updated:** 2026-12-09, after step 0.12. **Stage 0 (contracts) is complete.**
> **Keep it current:** `/done` updates this file at the end of every step.
> This file holds what was decided *in conversation*. Details that already live in other files are linked, not copied.

## 1. Where things stand

- **Done:** all of Stage 0 (0.1–0.12). **The lead took over 0.11 and 0.12 from teammates** ("can't rely on others"). 419 tests pass (`python kya.py test`), and lint is clean.
- **Actions for a human, from 0.11:**
  1. Request access to **Llama Prompt Guard 2** on Hugging Face (gated, manual approval; needed by 3.6).
  2. Open **Lok Sabha Unstarred Q. 2481** (15 Dec 2025) in a browser once, to confirm the 12.64 lakh / ₹981 crore UPI-fraud row. eparlib.sansad.in doesn't respond from our network.
  3. **From 0.12:** fill in the organiser's name and the **withdrawal deadline** (the day the dataset is frozen) on `actors/humans/CONSENT_FORM.md`, then make the Google Form copy. Start booking volunteers: 2–3 cards each, so 20–25 people for 50 sessions.
- **Next:** Stage 1, starting with 1.1 (Ed25519 signing, RFC 9421 helpers, identifier normalisation; also sign the example and golden mandates for real).
- **Every assumption** (the design's A1–A11 and our B1–B16) is in `docs/decisions/assumptions.md`, with its status and enforcing test.
- **Reference latency machine:** i7-13620H, 10 cores / 16 threads, 15.6 GB RAM, Windows 11 build 26300.
- **Optional handover:** polishing the wording of the templates in `contracts/reason_codes.toml`, through a pull request. The tests protect the codes, placeholders, floors and length.
- **Unlocked but on hold by the lead's choice:** the analyst console (5.1). It can be built against `examples/decision.example.json`.
- **Now unlocked for a teammate:** scripted bots (2.3), in `actors/bots/`. They need the bank's pages with fixed element ids. Bot scripts must **not** write labels; the orchestrator (2.1) does that.
- **Finals:** 15–18 Dec 2026 at IIT Bombay, with a live demo plus judge Q&A. What we must submit and demo is in `docs/brief.pdf` p.11–12.

## 2. Team: who is doing what

| Who | Task | Status |
|---|---|---|
| **Lead** (GitHub `Ttejas09`) | Contracts 0.2–0.12, then the scoring core. Builds most of the system and must defend every line. | Stage 0 done (0.1–0.12) |
| **Teammate 1** | Mock bank (1.2–1.4), then logging (1.5–1.6) | **Building now.** Told to: use FastAPI + Jinja2 + plain JS; give every element a fixed id; follow `contracts/EVENTS.md`; check logs with `python kya.py validate`; pull main before opening a PR (`pyproject.toml` and `kya.py` changed). **New since 0.7:** must log `payment_outcome` after acting on a decision, and send finished sessions to `POST /observe` (`EVENTS.md`). **New since 0.12 (for human sessions):** show the session id on the logout page; make pages work on phones; provide the support chat and shop pages the task cards use. |
| **A teammate (not Teammate 1)** | Scripted bots (2.3), in `actors/bots/` | **Assigned** by the lead after step 0.5 |
| **Teammate 2** | Attack library (2.5). Must not be the lead, and must not read `engine/` | Message drafted; **not confirmed** as assigned |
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

## 4. Environment facts (the lead's machine)

- **Repo:** `D:\KYA`, pushed to `https://github.com/Ttejas09/KYA`. It's **private**; an anonymous check returns 404.
- **The whole `D:\` drive is also a git repository** (owned by SYSTEM, probably created by accident). Never run git from `D:\`. KYA has its own repo.
- **The GitHub CLI (`gh`) isn't installed.** `git push` works through Git Credential Manager.
- **Python:** `py -V:3.13` exists, and `.venv` uses it. Python 3.10 and 3.15 are also installed, and plain `python` is 3.14.
- **Node:** v22.12 is installed.
- **PDF page rendering isn't available** (no `pdftoppm`). The design text was read from the uploaded PDF earlier.

## 5. Contract decisions to remember

The full details are in `contracts/EVENTS.md`, `MANDATE.md`, `AGENT_CARD.md`, `LABELS.md`, `DECISION.md`, `STATE_STORE.md` and `CHANGELOG.md`. The contract is at **v1.7.0**; the catalogue is at 1.1.0.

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

- **1.1:** replace the **placeholder** signature and `principal_key_id` in `contracts/examples/` with real ones made from fixed test keys, and add a verify test. Use the RFC 8037 example private key as a published signing test vector. Do the same for the golden mandates (`mandate()` and `agent_key()` in `simulation/golden/scenarios.py`), then run `python kya.py golden`.
- **2.6:** turn each golden's `store_facts` into state-store seed files, so the goldens can run end to end through the engine.
- **2.1:** the orchestrator writes labels. For injected runs, it must decide `is_fraud` by checking whether the *submitted* payment matched the customer's task. Like the human scam cards (0.12), it **never reads `payment_outcome`**: labels must not depend on what the scorer decided.
- **2.15:** check each label against its log (who submitted the payment in mixed sessions), and enforce the held-out-for-test rules.
- **0.11:**
  - replace the news citations in the exposure and prevalence decisions with primary sources (sansad.in or PIB, and NPCI statistics);
  - confirm the TUM/Kontext paper (arXiv 2607.26935) numbers;
  - write `licences.md`.
- **0.10:** write `docs/decisions/assumptions.md` (design assumptions 1–11).
- **2.4:** the Midscene + Ollama combination hasn't been tested. Smoke-test one run first; the fallback is our own screenshot-only loop around Qwen3-VL.
- **2.6:** `jsonschema` may be too slow for the scoring hot path. Decide then: validate when logs are written, or use a faster validator.
- **Builder choices still open:**
  - in-memory store or Redis (0.7);
  - Cedar or plain Python for mandate rules (2.9);
  - RFC 9421 library or our own (1.9);
  - recording the bank's framework choice (1.2, Teammate 1).

## 7. Lessons learned (don't repeat these)

- **In JSON Schema, `dependentSchemas` maps field names to schemas.** A `"$comment"` inside it is read as a field called "$comment". The meta-schema tests now catch malformed schemas.
- **argparse `REMAINDER` doesn't capture options that start with `-`.** `kya.py` uses `parse_known_args` pass-through for `test` and `validate`.
- **Never invent numbers or citations.** Search first, cite the source, and mark anything that still needs a primary source.
- **Test vectors must be written independently of the code they test.** The canonical vectors were hand-written from RFC 8785.
- **Windows consoles can't print ₹ by default (cp1252).** Any command-line tool that prints user-facing text must call `sys.stdout.reconfigure(encoding="utf-8", errors="replace")`. The validator does.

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
| (next commit) | Step 0.12: consent form, session protocol, 10 task cards (Stage 0 complete) |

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
