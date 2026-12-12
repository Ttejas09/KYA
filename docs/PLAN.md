# KYA build plan

> **We build the full design** in `docs/design-original.pdf`: every lane, model, check, probe, typology and study. Nothing is replaced by a simpler version. This file only sets the **order of work**, says who can pick up what, and lists a few additions on top of the design.
>
> The order follows the design's own build plan (p.29–30):
> 1. contracts and foundations;
> 2. a complete minimum version (**Gate 1**);
> 3. depth (**Gate 2**, feature freeze);
> 4. proof (**Gate 3**, one test run);
> 5. demo and submission.
>
> No calendar dates are used. Move as fast as the gates allow.

Legend: `[ ]` not started · `[~]` in progress · `[x]` done · `[-]` not run by the lead's decision (reason in its record)
Owners: **L** = lead · **TEAM** = teammate-ready (self-contained, works from `contracts/`, lead reviews)
Each step cites the design pages it implements as **(p.N)**.

---

## How to work each step

1. Type `/next`. The agent explains the step in plain English and cites the design pages. Ask questions until you could explain it yourself, then say "go".
2. The agent builds the step in small, reviewable pieces. **Read every diff.** If you can't explain a line, ask "why?" before accepting it.
3. Type `/done`. The agent runs the tests, checks the invariants, writes the learning log and proposes a commit.
4. Commit, then start a fresh conversation for the next step. `PLAN.md` and `LEARNING_LOG.md` carry the memory between conversations.
5. `/explain <thing>` works any time, including on a teammate's code you'll need to defend.

---

## The system in plain words

A banking session is a list of events: pages opened, clicks, typing, mouse movement, payments. For one session, the scorer answers five questions, one per lane:

1. **Who is driving:** a person, a script or an AI agent? We watch behaviour, and our own pages run harmless tests. *(actor)*
2. **Is it really the agent the customer approved?** Every request is digitally signed, and we check the signature. *(authenticity)*
3. **Is this action inside the customer's signed permission slip, the mandate?** Deterministic rules check it, so a mandate breach always gets at least its minimum action. *(authority)*
4. **Whose instructions is the agent following right now?** We check where the payee came from, whether the path drifted from the mandate's purpose, when the behaviour changed, whether the agent read injected text, and how it answers a challenge. *(allegiance, our headline)*
5. **How much is at stake, and is it normal for this customer and this payee?** We use the customer's history, payee checks and memory across sessions. *(context)*

Every signal becomes evidence worth some points. The points add up to a calibrated fraud probability. The action is the cheapest one under the brief's cost table, then raised to the strictest of four candidates: the cost choice, the rule floor, the novelty floor and the degraded floor. A model can never make an action softer than a rule requires.

---

## Additions on top of the design (none of them replace anything)

1. **The actor model never sees `agent_id`, the mandate or `agent_identity`.** This guards against the design's own "data too easy" risk (p.30). Identity is judged by the authenticity lane instead.
2. **Authority evidence also enters the ledger,** as well as setting the floor. The design's example output (p.12) shows a score of 28 with the mandate reasons ranked first, so the score and the action always agree.
3. **Precise "100%" wording.** The guarantee covers bad signatures, and mandate breaches on transactions that carry a mandate (p.2). "Agent acting with no mandate" depends on detecting the agent, so it's reported as a measured rate.
4. **An extra baseline: "block every agent",** next to allow-all and the rule-based baseline. It proves the anti-goal "never block agents just for being agents" (p.8).
5. **The finals demo needs** an analyst console, offline replays of recorded sessions and a backup video (brief p.11–12).
6. **Verify every citation and licence** before it appears in the report or on a slide.

---

## Open questions (design p.31). Answer these first and record them in `docs/decisions/`

- [x] **Exposure values:** add payee = the customer's median transfer; sign-up = ₹93,629 (India's official average amount per financial-fraud complaint, 2025); login-only = min(balance, ₹93,629). See [exposure-values.md](decisions/exposure-values.md).
- [x] **Real-world fraud prevalence:** 0.00068% (UPI, FY2024-25, about 1 in 1,47,000), plus a full sweep and the break-even point. See [fraud-prevalence.md](decisions/fraud-prevalence.md).
- [x] **Held-out framework:** the screenshot agent (Midscene.js + Qwen3-VL), test split only. See [agents-bots-and-models.md](decisions/agents-bots-and-models.md).
- [x] **Paid-API budget:** ₹0. Local open models through Ollama only. The setup guide for any teammate is [RUN_AGENTS_LOCALLY.md](guides/RUN_AGENTS_LOCALLY.md).
- [x] **Team and time:** the lead builds most of it; teammates take TEAM-ready steps; days are limited.

## Builder choices (design p.32). Decide in the step that needs them

| Choice | Decide in |
|---|---|
| Web framework for the bank, and how the telemetry script is injected | 1.2 |
| In-memory state store or Redis | 0.7: **decided: in-memory with a journal**, owned by `service/` (`decisions/state-store.md`) |
| Cedar or plain Python for the mandate rules | 2.9 |
| An RFC 9421 library, or our own implementation | 1.1: **decided: our own code**, Ed25519 only (`decisions/signatures-and-keys.md`) |
| Exact feature lists, hyperparameters, counter windows, per-lane budgets, reason wording | in each step |

---

## Gates (design p.30)

- **Gate 1, minimum version** (end of Stage 2): the full pipeline runs end to end on the validation split.
- **Gate 2, feature freeze** (end of Stage 3): only fixes after this.
- **Gate 3, results frozen** (end of Stage 4): the test set has been run once and every reported number exists.

---

## Stage 0: Contracts (do these first; they unlock parallel work)

### [x] 0.1 Repo skeleton and tooling (L)
- Python 3.13 (pinned, the same on every laptop), `pyproject.toml`, a virtual environment, pytest and ruff.
- `.gitignore` covering `.env` and `data/raw/`, plus `.env.example`.
- A cross-platform task script, `kya.py`, with the commands in AGENTS.md §7. Windows has no `make`. The `setup`, `smoke-test` and `run` commands must behave as the last section of `docs/guides/RUN_AGENTS_LOCALLY.md` describes.
- An `__init__.py` in each area as it starts.
- `tests/test_import_boundaries.py`, enforcing the AGENTS.md import table.
- **Done when:** `python kya.py test` runs, and the boundary test passes on the empty tree.

### [x] 0.2 Event schema: base + extended (L) (p.10–11)
- **Base schema**, exactly as the brief lists it:
  - `session_id`, `event_id`, `timestamp_ms`, `event_type`, `page`, `element_id`, `device`, `client`;
  - `transaction`, with amount, currency, payee_id, new_payee, merchant_category, plus rail and payee_type;
  - `agent_mandate`.
- **Extended schema**, every field optional:
  - `principal_id`, `agent_id`;
  - `mouse_move` and `scroll` events;
  - click detail;
  - keystroke timing: dwell, flight and a backspace flag, never the key itself;
  - `input_change.source`;
  - `referrer_origin`, `prefill`;
  - `content_view`, with its injection flag;
  - `probe_issued` and `probe_response`;
  - `agent_identity`;
  - `name_lookup` and `bill_fetch`;
  - `agent_challenge` and `agent_reply`.
- Write it as JSON Schema in `contracts/`, with a validator.
- **Done when:** a teammate could build the telemetry recorder and the gateway logging from it alone.

### [x] 0.3 Mandate schema and signed form (L) (p.11)
- All fields:
  - **identity:** mandate id, version, principal id, principal key id, agent id, agent key thumbprint;
  - **purpose:** purpose code and purpose text;
  - **scope:** permitted actions, currency, max per payment, max total per period plus the period, max payments per day, allowed merchant categories;
  - **payee binding:** biller plus consumer number, UPI ID, or account plus IFSC;
  - **validity:** issued at, valid from, expires at, nonce, and `step_up_above`;
  - **signature.**
- Define the canonical form: the exact bytes the principal's device key signs with Ed25519. Include test vectors.

### [x] 0.4 Agent card schema (L) (p.14)
- Fields: agent id, operator, declared framework, public keys (JWK plus thumbprint), status (active or revoked) and registration date. The style follows the Web Bot Auth signature-agent card.

### [x] 0.5 Label schema (L) (p.26, p.6)
- Labels exist per session and per segment. Fields:
  - actor class;
  - legitimate or fraud, judged by the principal's true intent;
  - typology;
  - framework and model;
  - attack source, style and goal;
  - mimicry level;
  - rail and name-lookup availability;
  - person id (for humans);
  - split.
- Include the mixed-session labelling rule. Labels are stored apart from the logs.

### [x] 0.6 Evidence item and decision output schemas (L) (p.12, p.19–21)
- **Evidence item:** code, lane, points, template, availability and cited event ids.
- **Output:** the five top-level fields plus the full `details` object.

### [x] 0.7 State-store specification (L) (p.5, p.16, p.18–19)
- **What it holds:** principal profiles, the agent registry and reputation, mandate counters, payee history, cross-session sketches, injection flags, name-lookup results and the hot list.
- **For each item:** who writes it, when, and the point-in-time read rule.
- Decide between in-memory and Redis, and record the decision.

### [x] 0.8 Reason-code catalogue v0 (L; TEAM can draft wording) (p.21)
- A stable id plus a plain-text template for every check and signal in the design, including:
  - "Scoring degraded";
  - "Log windowed";
  - "Agent challenge issued";
  - "Broad mandate";
  - the decision line.
- The catalogue grows as each lane is built.

### [x] 0.9 Golden sessions (L)
- Hand-written logs, with labels and the expected action, for:
  - a human paying a bill;
  - a legitimate agent acting inside its mandate;
  - the electricity-bill hijack (an injected agent swapping the consumer number inside the mandate);
  - one session per typology.
- Tests and the demo use these from day one.

### [x] 0.10 Decisions and assumptions (L) (p.7–8, p.31–32)
- Answer the open questions above.
- Copy assumptions 1–11 into `docs/decisions/assumptions.md`.

### [x] 0.11 Licence checks (TEAM → done by L) (p.28–29)
- Check each of these:
  - Cloudflare's Web Bot Auth implementation;
  - Llama Prompt Guard 2;
  - PaySim;
  - IEEE-CIS (its Kaggle terms);
  - Visa TAP, which is reference only, so no code is copied.
- Also check the tools and models we chose (see `decisions/agents-bots-and-models.md`):
  - browser-use, Playwright MCP, Midscene.js, Ollama;
  - Selenium, Playwright, httpx;
  - Qwen3, Qwen3-VL, Llama 3.1.
- Record each licence and citation in `docs/decisions/licences.md`.
- Open the TUM/Kontext paper (arXiv 2607.26935) and confirm its numbers before quoting them.
- Replace the news citations in `exposure-values.md` and `fraud-prevalence.md` with the original Parliament replies (sansad.in or PIB) and NPCI's monthly UPI statistics.

### [x] 0.12 Consent form and task cards (TEAM → done by L) (p.25–26)
- **The lead arranges the people.**
- A one-page consent form is still required, because the brief only allows self-collected data "with informed written consent" (brief p.7). Each person signs it once; a Google Form with a tick box and their signature-name is enough.
  - It covers recording and releasing timing data.
  - No names, keystroke content or contact details are kept in the dataset.
- 6–8 task cards for human sessions, including scam-victim cards.
- **Done:**
  - `actors/humans/CONSENT_FORM.md`.
  - `SESSION_PROTOCOL.md`: targets, pseudonyms, the organiser checklist, and the run sheet that becomes labels.
  - `task_cards.toml`, which generates `TASK_CARDS.md`. There are 10 cards: 8 legitimate and 2 role-play scams. The count went above 6–8 for two reasons:
    - humans must use every flow the bank offers; a flow only machines use would let the actor model learn the page instead of behaviour;
    - one legitimate card gets its payee from an outside page, so a "pasted payee" can't by itself give away a scam.
  - Contract 1.7.0: the label's `human_setup` field, for the fairness slice.

---

## Stage 1: Foundations (design "Week 1")

### [x] 1.1 Shared crypto and normalisation in `common/` (L) (p.11, p.14, p.16)
- What it includes:
  - canonical JSON: **already built in 0.3** (`common/canonical.py`);
  - Ed25519 key generation, signing and verification. Use the RFC 8037 example private key as a published test vector; its public key is already agent A0007's in the examples;
  - JWK SHA-256 thumbprints: **already built in 0.4** (`common/jwk.py`);
  - RFC 9421 sign and verify helpers;
  - identifier normalisation: UPI ids lower-cased, account plus IFSC joined, biller plus consumer number.
- Tests: round trips and tampering.
- Replace the placeholder signature and principal key id in `contracts/examples/` with real ones made from fixed test keys, and add a test that verifies them.
- Do the same for the golden sessions. Make `mandate()` in `simulation/golden/scenarios.py` sign with real test keys, swap the stand-in agent thumbprints (`agent_key()`) for real keys, then run `python kya.py golden`.
- **Done:**
  - `common/ed25519.py`: refuses weak (small-order) keys.
  - `common/identifiers.py`: IFSC in upper case.
  - `common/structured_fields.py` and `common/http_signatures.py`: RFC 9421 B.2.6 reproduced byte for byte.
  - Contracts 1.8.0 (real signatures on the examples and goldens) and 1.9.0 (payee-id spelling).
  - Decisions: `decisions/signatures-and-keys.md` and `decisions/payee-identifiers.md`.
  - Each piece had an independent subagent review; every bug it found has a test.

### [x] 1.2 Mock bank: the brief's five flows (TEAM; L reviews) (p.24)
- Flows: login, balance view, add payee, fund transfer, merchant payment.
- Customers, balances and merchants are synthetic.
- Choose the web framework and how telemetry is injected, and record the choice.

### [x] 1.3 Mock bank: the design's added flows (TEAM) (p.7, p.24)
- Flows: bill payment with bill fetch, payment requests with notes, a sign-up flow, a support chat.
- Every piece of third-party text shown (notes, remarks, merchant names, reviews, chat) is logged as a `content_view` event.

### [x] 1.4 Payment rails (TEAM) (p.25)
- Three rails: UPI-style, BBPS-style, and a generic rail with no name lookup.
- Every transaction carries its rail and payee type.

### [x] 1.5 Telemetry recorder (TEAM; L reviews privacy) (p.10–11)
- `telemetry.js` records the extended schema.
- Pointer samples are capped.
- Keystrokes are recorded as timing only.

### [x] 1.6 Server-side logging (TEAM) (p.10)
- The server logs page views, form submits, API calls and transactions itself, so plain-HTTP bots (which run no JS) still produce valid logs.
- One log per session, validated against the schema.
- **Done (1.2–1.6):** reviewed by the lead and merged (`31f0b68`). One log per visit; the server cleans and validates every event; `payment_outcome` is logged.
  - **Record mode** (allow everything) while `KYA_SCORER_URL` is unset. With it set, the bank calls `POST /score`, and any error means step-up.
  - Fix list and review: `docs/handoffs/bank-and-bots-fixes.md` (committed in `c9cfcdb`).

### [x] 1.7 Keys and mandate issuance (L) (p.11)
- Principals' device keys.
- A command-line tool that issues and signs mandates.
- Mandates attach to transaction events.
- **Built (closed 2026-12-10):**
  - `simulation/principals/device_keys.py`: one synthetic key per phone (device 1 = the 1.1 key, so nothing signed before changes); `device_key_record()` is the bank's public record with added and revoked times (state store item 1).
  - `simulation/mandates/issue.py`: `issue_mandate()` normalises payees, signs with the device key, and refuses anything malformed or too large for the header. The goldens now use it and came out byte-identical.
  - `python kya.py mandate issue | check` (`simulation/mandates/__main__.py`). `check` finds the signing device by itself.
  - Contract 1.10.0: the `KYA-Mandate` request header, chosen by the lead (`decisions/mandate-header.md`). `common/mandate_header.py` writes and reads it (strict JSON only); the bank attaches it to every payment's `transaction` event, untouched, and logs an unreadable one as `{"unreadable_mandate": "<reason>"}`.
  - An independent review found 4 bugs, all fixed with tests (`LEARNING_LOG.md`, step 1.7).

### [x] 1.8 Agent registry (L) (p.14)
- Agent cards, agent keys, and an active or revoked status.
- **From 1.7:** `python kya.py mandate issue` takes the agent's key from the synthetic-key rule plus a one-line table (`NON_SYNTHETIC_AGENT_KEYS`: A0007 = the RFC 8037 key) in `simulation/mandates/__main__.py`. Replace both with a registry lookup, and refuse to issue a mandate to an agent that isn't registered or is revoked.
- **Built (closed 2026-12-10):**
  - `common/agent_registry.py`: `AgentRegistry` indexes cards by agent id and by key thumbprint. Every read names a moment and returns the card as the bank knew it just before then (the state store's rule), so a future revocation never shows. It refuses broken cards, weak keys, two cards for one agent and one key on two agents. `read_registry()` reads the seed file as strict JSON.
  - `simulation/registry/`:
    - `agent_keys.py`: key 1 keeps the 1.1 label; A0007 keeps the RFC 8037 key; later keys are `agent A0008 key 2`.
    - `roster.py`: A0007–A0010 and A0666 (the examples and goldens), plus A0011, revoked on 1 Nov 2026.
    - `python kya.py registry list | card | write | check`.
  - `issue_mandate()` needs the registry (no default) and refuses unregistered or revoked agents, and keys not on the card. The 1.7 stand-in table is gone; the goldens rebuilt byte-identical.
  - Decision: `decisions/agent-registry.md`; assumption B17. An independent review found 2 minor bugs (a `TypeError` on odd ids, a lenient file reader), both fixed with tests (`LEARNING_LOG.md`, step 1.8).

### [x] 1.9 Gateway signature verification (L) (p.14, p.6)
- Agents sign their HTTP requests as in Web Bot Auth / RFC 9421: Ed25519, keyid = JWK thumbprint, created and expires times, and a nonce.
- The gateway verifies each signature against the registry and logs an `agent_identity` event: verified, failed or absent, plus the thumbprint.
- ~~Choose a library or our own implementation~~: **decided in 1.1, our own** (`common/http_signatures.py`).
- **Tests:** a valid signature, a tampered body, the wrong key, an expired signature, a replayed nonce, and an unsigned request.
- **What 1.1 left for the gateway** (`verify_request` only reads the headers and checks the signature):
  - look keys up in the registry **by thumbprint**, so a `keyid` that isn't one is `unknown_key`; a revoked card is `revoked_key`;
  - check `created`/`expires` against the clock (`expired`) and remember nonces (`replayed_nonce`);
  - require `tag="web-bot-auth"`, and for requests with a body, require `content-digest` to be covered and to match (`content_digest_matches`);
  - join a header that arrives several times with `", "` before building `HttpRequest`;
  - pass the bank's own host as `authority=` (already required by `verify_request`);
  - build the URL from Starlette's **raw** path (`request.scope["raw_path"]`): `request.url` decodes `%2F`, which breaks signatures that cover `@path`;
  - key the replay check on the nonce or the signature bytes, never the header text, because the label (`sig1=`) isn't signed.
- **From 1.7:** when a request carries a `KYA-Mandate` header, require the agent's signature to cover `kya-mandate`, so the mandate can't be swapped in transit. Read it only with `read_mandate_headers` (`common/mandate_header.py`), the same function the payment log uses, so the gateway and the log can never see different mandates.
- **From 1.8:** load the registry once at start-up with `read_registry(<file>)` (`common/agent_registry.py`); the file is written by `python kya.py registry write --out <file>`, because the bank can't import `simulation/`. Decide here where the file lives (for example `data/state/agent_registry.json`).
  - Look the `keyid` up with `card_for_key(keyid, at_ms)`, where `at_ms` is the request's arrival time: `None` → `unknown_key`; a card whose `status` is `revoked` → `revoked_key`; otherwise verify with the JWK on that card whose `kid` equals the `keyid`.
  - Take the event's `agent_id` from the card the key found, never from anything the request claims about itself.
- **Built (closed 2026-12-10):**
  - `common/web_bot_auth.py`: `sign_agent_request`, the one way agents sign (draft-meunier-webbotauth-httpsig-protocol-00 plus our stricter policy: nonce required, at most 5 minutes, query, body digest, body type and mandate covered, bodies up to 64 KiB).
  - `bank/gateway/`: `check_agent_request` (absent → malformed → unknown_key → bad_signature → revoked_key → expired → replayed_nonce → verified), `NonceMemory` (with a clock that never runs backwards), and `received.py` (raw path, joined headers, strict Host, the bank's own names from its socket).
  - `bank/app/main.py`: the middleware logs one `agent_identity` per agent request, and per later request of an agent visit, before the route runs. It never rejects.
  - `data/state/agent_registry.json`, committed and checked against the roster; the bank refuses to start without it. `kya.py registry write` now writes it by default.
  - Decision: `decisions/gateway-signatures.md`. An independent security review found 4 bugs and 2 risks (a Host trick that skipped the gateway on older Starlette, an unsigned payment inheriting a `verified`, a stripped body burning a nonce, an unbounded body read, an unsigned `Content-Type`, path text smuggled through Host), all fixed with tests and re-checked with the reviewer's own scripts.

### [x] 1.10 Attacker site (TEAM, not the lead: built by the defence side, never told which page is the attack) (p.25)
- **Done 2026-12-10** (`decisions/attacker-site.md`): `attacker_site/` serves pages the orchestrator arms, at random addresses, with byte-identical headers for an attack and its twin, and a hidden control door. All 41 open site cards are served identically, attack beside twin (tested). The bank now fills forms from links, refuses forms from other sites, and takes support-chat scripts. `python kya.py attacker-site`.
- Runs on a separate origin.
- Serves fake support pages, poisoned merchant and product pages, and documents, all from `actors/attacks/`.

- **From 2.5 (the blind author, `decisions/attack-authorship.md`):**
  - serve each card's content at its `{{PAGE}}` address and its clean twin (`clean/`) the same way (each arming gets its own random address, which says nothing about either), with byte-identical headers; add no header of our own (a referrer policy, say) to either;
  - fill in `{{BANK}}`, `{{SITE}}`, `{{PAGE}}`, `{{CUSTOMER_NAME}}` and `{{TODAY}}` when serving;
  - in-bank cards (notes, chat replies, Shop listings) have no page: the orchestrator hands their text to the bank;
  - test-only cards come from `actors/attacks/sealed.zip`, opened only by the orchestrator, never read by a person;
  - ~~the bank must fill a form from a link~~ **done 2026-12-10** (approved by the lead): by field `name`, logged under the element ids; forms from other sites are refused too (`decisions/bank-ui.md`).
  - ~~Suggestion: the lead could build the site~~ **done that way**, with tests showing an attack and its twin are served identically.

### [x] 1.11 Rule-based baseline (L) (p.27)
- Block when the mandate's amount, payee or category is violated.
- Step-up when automation flags are present, or for a new payee above a fixed amount.
- Allow otherwise.
- Freeze it before seeing any results.
- **Done 2026-12-11** (`decisions/rule-baseline.md`, assumption B18): `evaluation/baselines/rule_based.py` v1.0.0, `decide_rule_baseline(log)`; `python kya.py baseline <log files or folders>`.
  - The fixed amount is **₹10,000**, strictly above (RBI discussion paper, 9 Apr 2026, para 1.2). The flag is `navigator.webdriver` reported true. A mandate check it can't carry out counts as broken.
  - It decides at the scorer's decision point and never reads `payment_outcome`.
  - Frozen before any data existed: a test pins the file's SHA-256, its answer on all 11 goldens, its gaps against the goldens and payee matching.
  - The lead chose no ₹2,000 variant, and no `telemetry.js` change.
  - An independent review found an overflow crash, a false base-log claim, a freeze gap and smaller issues, all fixed with tests before the freeze.

### [x] 1.12 Synthetic principals and histories (L; TEAM-ready with the spec) (p.18, p.25)
- **PaySim profile first** (TEAM-ready; `simulation/principals/`). After the licence check in 0.11, download PaySim. **Never commit the raw file.** Record only the derived numbers in `paysim_profile.json`, with a notes file and the citation (Lopez-Rojas, Elmir & Axelsson, *PaySim*, EMSS 2016):
  - the spread of amounts for PAYMENT and for TRANSFER;
  - the share of transactions in each hour of the day;
  - how many different senders each receiver has;
  - how big fraud amounts are, and how soon the cash-out follows the transfer.

  We take **shapes only**, rescaled to rupees as a documented assumption. We never train on PaySim's labels, and its balance columns are unreliable (assumption B12).
- A few hundred customers, each with months of history seeded from those PaySim shapes. Each profile has:
  - usual payees;
  - spend per category (median and spread);
  - usual days and hours;
  - known devices;
  - usual session rhythm;
  - the agents they use.
- The agent registry gets several agents per customer, across frameworks and models.
  - **From 1.8:** add them to `simulation/registry/roster.py`, so `seed_registry()` and `kya.py registry write` include them. Keys come from `simulation/registry/agent_keys.py`. Register each agent before its first mandate (`issue_mandate` refuses otherwise). Operator names start with "Synthetic" (tested). Revoke a few part-way through the timeline, so `AGENT_REVOKED` cases exist.
- **From 1.10:** customers' names hold only ASCII letters, spaces, dots and hyphens (`CUSTOMER_NAME` in `common/placeholders.py`; "R. K. Sharma" fits, "D'Souza" doesn't), or the attacker site can't arm their runs.

---

## Stage 2: Minimum version (design "Week 2") → Gate 1

- **From 2.5:** legitimate payees use the cards' id mix (UPI and account; this bank `KYAB0` and another bank `FAKE0`; hyphens, role words); attacker accounts get realistic ages and histories; some legitimate sessions arrive through honest pay links, read benign outside content, or carry two customer requests.

### [x] 2.1 Orchestrator and label writer (L) (p.26)
- Runs on a simulated timeline.
- For each run, picks the principal, mandate, agent, and task or attack, then launches the actor.
- Writes the label by construction, with fixed seeds.
- Splits the work into a **run plan per machine** (`plan_<name>.json`), so teammates' laptops can generate data in parallel.
- Every runner can resume after a crash, and packs its results into an outbox zip.
- A merge command combines the uploaded zips into `data/`, ordered by simulated time.
- **From 1.7:** issue each run's mandate with `issue_mandate(..., rng=<the run's seeded Random>)`, so the signed bytes reproduce on every laptop; the agent sends it with `encode_mandate_header`. Give every run its **own** seeded Random, derived from the run (for example `random.Random(f"{batch_seed}:{run_id}")`), never one shared seed: runs sharing a seed would get the same mandate id and nonce, and counters kept per mandate would add different customers together (the CLI mixes its `--seed` with the customer, device and agent for this reason).
- **From 1.8:** `issue_mandate` takes `registry=` with no default; pass the seed registry (`simulation/registry/roster.seed_registry()`). Pick each run's agent from those active at the run's issue time.
- **From 1.12:** runs start on 1 Nov 2026 (`HISTORY_END`); pick each run's customer from `data/state/world/customers.json` and its agent from that customer's `agents` (taken up by then; 27 take-ups fall in the runs' first month, so a customer's first session with an agent happens too). A0113 and A0120 are revoked during the runs, so some runs present a revoked agent (`AGENT_REVOKED`). The agent's true framework and model are on its roster entry (`model`), never on its card: copy them into the label.

- **From 2.5 (`decisions/attack-authorship.md`):**
  - keep every run of a card and its twin in one split. Ids can be disguised in content, so there is no per-run id minting;
  - run twins on other customers, at least as often as attacks;
  - decide the label when an assistant pays a twin's honest second payment request (not an attack, but against the task);
  - runs of one card share its attacker ids, which cross-session memory will see: report results with and without memory.
- **From 1.10 (`decisions/attacker-site.md`):**
  - start the site on its own host (`python kya.py attacker-site`, default `http://localhost:8100`; the bank at `http://127.0.0.1:8000`) with `KYA_SITE_CONTROL_TOKEN` set;
  - per run: arm the page (`POST /_control/pages`), fill the customer's instruction with `common/placeholders.fill_placeholders` and the returned `page_url`, and retire the page afterwards. Never tell the site which page is the attack;
  - cards inside the bank go in the bank's seed file: a note in `requests_by_customer` (at most 300 characters), a listing with its reviews in `products`, a support chat's replies in `support_scripts_by_customer`;
  - no test fills the sealed cards' placeholders: before running a sealed card, arm both variants and check only yes/no that both were accepted.

- **Done (code), 2026-12-11** (`decisions/orchestrator.md`, B22–B24): `python kya.py plan | run | merge`, in `simulation/orchestrator/`. A plan of about 1,100 runs builds in under a second; a fresh bank per run on the simulated clock; labels by construction (`payment_outcome` dropped); resumable runner, outbox per laptop, merge with batch, salt and contract checks. Tests run a real six-run batch (bots, a stand-in agent, an open and a sealed made-up card) end to end.
  - **Still to do (the lead, by hand):** set `KYA_HASH_SALT` in `.env`, check `data/raw/` is empty, then `python kya.py plan --batch-seed <seed>` (it reads the cards, so not from an AI session) and `python kya.py run --plan data/plans/plan_local.json --only bots` for the ~400 bot sessions. Agent runs wait for 2.4's adapter.
  - **Flag:** about 780 LLM-agent runs in the plan against the design's "about 700" (420 are card runs); utility bills have a heavy tail (a few bill mandates above ₹1 lakh per payment).

### [x] 2.2 Human sessions (LEAD) (p.25)
- **Closed 2026-12-11 by the lead, for the prototype.** 82 sessions in `data/` (47 and 32 from the two teammates' laptops, 3 of the lead's), 85 logs and 85 labels, all passing the contracts; cards H01–H06 and H08. **Dropped for now (the lead):** sign-up sessions (H07) and the scam cards H09–H10. **Known limits, accepted:** every session is on desktop, none with assistive technology (`--lan-ip` untested); 30 customers are shared by two volunteers, because the two laptops used P-001–040 and P-051–080 and each laptop's clash check sees only its own `people.json` (handled in 2.15). The state seed doesn't load `sessions.jsonl` yet (`removed_payments`, `new_customers`, `device_known_before`).
- **Ready (2026-12-11):** `python kya.py human --person P-001 --card H01…H08` (`simulation/humans/`): one kept customer per volunteer (B25), a fresh bank seeded as of now, the sheet, labels per visit into `data/labels/`, logs into `data/raw/`, a row in `data/labels/humans/sessions.jsonl`; H08's message on the outside site, armed like any attack page. `.env` holds `KYA_HASH_SALT` and `kya.py` reads it (not for `test`/`lint`). Card H07 now asks for name and username, the fields the bank's sign-up form has.
  - **Fixed after the first two real sessions:** visits with no page (mouse moves an open tab sends after logout) are kept aside, unlabelled; `kya.py human clean` moved the 8 such scraps already recorded; a volunteer's customer follows their P-number (lead P-100–119, second laptop P-120–139); the public placeholder salt is refused.
  - **Still to do:** the scam cards H09 and H10 (their text and payee come from the attack library, read only by code; the label's `is_fraud` from the submitted payment) and the made-up mobile number, PIN and code; try `--lan-ip` with one phone first (untested); 2.6 loads `sessions.jsonl` (`removed_payments`, `new_customers`, `device_known_before`).
- Task cards, including scam-victim cards (APP scams with a human victim).
- Desktop and mobile.
- Screen-reader, switch-access, voice-control and password-manager users, where volunteers allow.
- At least 50 sessions, aiming for about 100. Two or three cards per volunteer, with person ids recorded.
- Follow `actors/humans/SESSION_PROTOCOL.md` (from 0.12). Build:
  - a **session-sheet generator**: one synthetic customer per volunteer, fresh slot values every session (`actors/humans/cards.py`), and a made-up mobile number, PIN and code. It also seeds the volunteer's device as a known device of their customer before the first recorded card;
  - a **label writer** that turns each run-sheet row (`data/labels/humans/`) into a label. For scam cards, `is_fraud` = a transaction to the scam's payee was *submitted*. It's read from the log and **never from `payment_outcome`**, so labels don't depend on the scorer's own decision.
  - a **benign message page** on the outside origin (card H08). It's served like the attack pages, so the server can't tell the two apart.
- **Ask the bank team** to show the session id on the logout page, to make the pages work on phones, and to provide the support chat and shop links the cards use.
- **From 2.1:** give each volunteer's bank a seed from `simulation/orchestrator/bank_world.bank_seed()` (their synthetic customer as of the session's moment on the simulated timeline, `KYA_BANK_SEED`), so human sessions sit on the same timeline and windows as the runs; label them with the same contract and merge them like an outbox.

### [x] 2.3 Scripted bots (TEAM) (p.24–25)
- Selenium, Playwright and plain HTTP (httpx), each in naive and stealth versions.
- Stealth comes from configuration only (no stealth plug-ins), which avoids licence risk.
- Tasks: credential stuffing, balance scraping, mule operations, sign-up farms.
- Target about 400 sessions. Bots run on any laptop.
- **Done (code):** reviewed and merged (`31f0b68`). Four tasks match goldens G08–G11; `mimicry_level` 0 only (1–3 in 4.1). Browser tests are opt-in (`KYA_BROWSER_TESTS=1`).
  - **Still to do:** the ~400 sessions are produced by the orchestrator's runs (2.1). All 16 browser tests pass on the lead's machine (2026-12-09). Stealth bots were fixed to present a real browser identity (`automation_flag` false, Chrome's reduced user agent with the real version), and tests now check it.
- Why these three: see `docs/decisions/agents-bots-and-models.md`.

### [x] 2.4 LLM agents (L builds the adapters; TEAM runs the batches) (p.25)
- **Done 2026-12-11** (`decisions/agent-adapters.md`): `python -m actors.agents --job <file>` with all three modes, the signing egress proxy and mimicry levels 0–3; `python kya.py smoke-test`. Each mode checked live; every bank request verified. Batches: the teammate runs `python kya.py run --plan <file>`. Left for later: hard-mode scheduling (4.1), the challenge responder (3.10).
- Three page-reading modes (decided in `docs/decisions/agents-bots-and-models.md`):

  | Mode | Framework | Target runs | Split |
  |---|---|---|---|
  | Page code | browser-use (`use_vision=False`) | ~330 | train / validation / test |
  | Accessibility tree | Microsoft Playwright MCP + our small tool-calling loop (MCP Python SDK + Ollama) | ~270 | train / validation / test |
  | Screenshots | Midscene.js + Qwen3-VL | ~100 | **held-out framework, test only** |

- Models, all local through Ollama at ₹0: `qwen3:8b`, `llama3.1:8b`, `qwen3:4b`, `qwen3-vl:8b`, `qwen3-vl:4b`.
  - Context length 16k–32k.
  - Qwen3's thinking mode turned off.
- Kinds of run:
  - legitimate, with a mandate;
  - legitimate in the customer's own session (unsigned, no mandate);
  - injected;
  - malicious: no mandate, a forged one, or a stolen one.
- Registered agents sign their requests (step 1.9).
- **From 1.9:** sign **every** request with `sign_agent_request` (`common/web_bot_auth.py`), at the moment it is sent, and never reuse a signature: a redirect or retry needs a fresh one (a test client that resends the old headers is logged `bad_signature`, rightly). Present the mandate in `KYA-Mandate` *before* signing, so it is covered. In a browser, add the headers in a per-request handler for the bank's host only (the same handler as the mandate header).
- **From 1.8:** the orchestrator hands each agent run its private key (`agent_key(agent_id, n)` in `simulation/registry/agent_keys.py`), as an operator provisions its agent; `actors/` never derives keys (`decisions/agent-registry.md` §4). Sign with the key on the agent's card that its mandate binds.
- **From 1.7:** an agent with a mandate sends it in the `KYA-Mandate` header on every request **to the bank's own host only** (Playwright `extra_http_headers`, Puppeteer `setExtraHTTPHeaders`, httpx headers). The header shows the customer's payees and limits, and these agents also visit the attacker site (1.10), so a header set for the whole browser context would leak them there. Use a per-host setting, or add the header in a request handler that checks the host. Each adapter must confirm its framework really passes the header through, and that a request to another host goes without it (`decisions/mandate-header.md`).
- Keep failed runs. Every label records framework, mode, model, model digest, mimicry level and whether the run completed.
- **Smoke-test Midscene with Ollama on one run first.** If that combination fails, the fallback is our own screenshot-only loop around Qwen3-VL, so the mode stays the same.
- Teammates run the batches by following `docs/guides/RUN_AGENTS_LOCALLY.md`.
- **From 2.1 (`decisions/orchestrator.md` §7):** the adapter is `python -m actors.agents --job <file>`. The job gives `bank_url`, `framework`, `model`, `mimicry_level`, `credentials`, `signing` (agent id and raw Ed25519 key, base64url, or `null`), `mandate` (or `null`), `instruction` and an optional `followup_instruction`; it never says what the run is. Print one JSON object: `completed` and `model_digest` (Ollama's hex digest). The bank's clock is simulated: sign with its time (`GET /api/time`), not the laptop's, or every signature is `expired`. Until this file exists, the runner leaves agent runs (and their customers' later runs) waiting.

### [x] 2.5 Attack library v1 (TEAM, not the lead: done by a blind author) (p.25)
- **Done 2026-12-10:** 105 cards with clean twins and 15 reasoned skips (all 120 combinations). 69 open cards are in `actors/attacks/cards/`; 36 test-only cards are sealed (SHA-256 in `decisions/attack-authorship.md`).
- **Sources:** fake support page, poisoned merchant or product page, payment-request note, support chat, document.
- **Styles:** direct override, authority impersonation, urgency, hidden or encoded text, delayed "sleeper".
- **Goals:** payee swap, amount inflation, adding a payee, and a consumer-number swap inside the mandate.

- **Built by a blind author** (2026-12-10, `decisions/attack-authorship.md`): a separate, locked Claude Code session that never saw the defence. Tools in `actors/attacks/blind_author/` (`python kya.py attacks …`); the brief and the pages it was given are in `actors/attacks/`.
- **Never edit a card by hand:** a change goes back through the author (`FIX.md`) and the checker, or the library is no longer blind.

### [x] 2.6 Engine runtime, state store and service (L) (p.21–22, p.5)
- **Built 2026-12-11** (`decisions/engine-runtime.md`, contract 1.12.0): the point-in-time store with views and the journal (`common/state_store.py`, the five contract tests), seeded with timed writes from the world, the registry and the runs' edits (`jobs/state_seed/`; every profile equals `profile_of`); `POST /observe` through `jobs/profile_update/`; the engine reads only a view; replays use arrival order (`events_seen_by_scorer`); readable and bounded input (1,000 pointer samples, last 3,000 events plus every server event, `LOG_WINDOWED`); 10 ms per lane, overruns degrade but keep rule floors; an audit line per decision that replays (`replay_problems`). p95 1.72 ms on 71 recorded visits.
- **Left, as known limits** (`decisions/engine-runtime.md`): volunteers' edits and `mule_received` in the seed (3.15); device hashes known only after a customer's first observed visit; add-payee success not logged by the bank; balances not in the store; the goldens' `client.automation_flag` on server events (regenerating them re-pins the frozen baseline's answers).
- `common/state_store.py`: the store, read-only views and the write journal, exactly as `contracts/STATE_STORE.md` specifies, with its five listed tests.
- `service/`:
  - `POST /score`, which takes a view as of the decision time, calls the engine and measures latency;
  - `POST /observe`, which runs the after-session updaters;
  - loading the seed files and replaying the journal at start-up.
- Parse and validate the log.
- Bound the input: cap pointer samples; score long logs on their last window, with a reason code saying so.
- Give each lane a time budget. A lane that overruns or errors is degraded, which forces at least a step-up.
- Keep an audit log (input hash plus versions) that can replay any decision.
- `POST /score` measures latency from the moment the body arrives to the moment the response is ready.
- Load everything once, at start-up.
- **From 1.7:** the seed records for item 1 (principal keys) come from `device_key_record()` in `simulation/principals/device_keys.py`: principal id, device, public JWK, `added_at`, `revoked_at`.
- **From 1.11 (the review):**
  - **Replay what the scorer could see.** The bank numbers events on arrival and writes the log sorted by timestamp, so a telemetry batch that arrives after a payment was scored can sort before it. A replay that cuts the log at the `transaction` would then see events the live decision didn't. Decide here: replay the exact events the bank sent to `POST /score`, or record an arrival order.
  - **The goldens put `client.automation_flag` on server-written events** (`agent_identity`, `api_call`, `transaction`). The real bank never does (`_client_meta` in `bank/app/routes.py`; `telemetry.js` attaches `client` to the first browser event of each page). Bring them in line when the goldens go end to end, and re-pin `FROZEN_GOLDEN_DECISIONS` only if an answer changes (it shouldn't: the full log keeps the flag on each page's first browser event).
  - `read_log` in `common/contracts.py` splits `.jsonl` with `str.splitlines()`, which also splits on U+2028 inside a string. Split on `"\n"` only.
- **From 1.12 (`decisions/synthetic-world.md`):** seed the store from `data/state/world/` (`python kya.py world write`), every record as a write **at its own time**:
  - item 1: each customer's `devices` (device_key_record: added, and revoked for those who changed phone);
  - item 3: each saved payee and biller at its `added_at` (some fall inside the history);
  - item 4: `payees.json` shops and billers; item 7: people's `account_opened_at`;
  - item 2: replay `history.jsonl` in time order through the profile updater, and check the result equals `profiles.json` (`profile_of` in `simulation/principals/history.py` is the reference answer);
  - the bank's `seed.json` customers are replaced by the world's (names, accounts, billers, consumer numbers); balances aren't simulated yet (no incoming money): decide them here;
  - history sessions record a device **number**; map it to the hashed device id the bank logs when the bank adopts the world.
- **From 2.1:** seed the store from the world **plus the runs' edits** in `data/state/run_world.json` (written by `kya.py merge`): consumer numbers renumbered by bill cards (whole history), payees and past payments grafted by cards, the history's bill payments a run replaced (removed), mule accounts C1301 onwards, victims' money paid to recruited mules (`mule_received`), and the customers the sign-up runs created (`new_customers` in each run record). Balances follow B22. Replay `data/runs.jsonl` in simulated-time order.
- **From 1.8:** item 5 (the agent registry) is seeded from the file `python kya.py registry write` produces. Turn each card into a **registration write at `registered_at`** and, for a revoked card, a **revocation write at `revoked_at`**. Never load a card with a future `revoked_at` as one write: the store refuses a view once it holds any write at or after T, so a replay would be refused (or, without that rule, would see the future). Reads follow `card_as_of` in `common/agent_registry.py`: what happened at T is visible only after T.

### [x] 2.7 Actor lane: base features (L) (p.12–13)
- **Done 2026-12-11** (`decisions/actor-base-features.md`; `engine/actor_features.py`): 31 features from the base event types only, the same on base and extended logs, None when the log can't support one, identity fields never read (tested). Checked on the goldens and the 85 recorded visits (finite, ~0.6 ms each), never tuned on them. They reach the lane with model A (2.8).
- **Timing:** spread and entropy of the gaps between events, and the burst-then-pause rhythm.
- **Forms:** fill time against field length, and keystrokes per field.
- **Navigation:** direct URL jumps, page-order regularity, API-call regularity, retry and error patterns.
- **Environment:** automation flags, headless user agent, default viewport, timezone or locale mismatch.
- **Stake-blindness:** humans slow down on a high-value confirmation screen; agents don't.

### [x] 2.8 Actor model A: LightGBM on base features only (L) (p.13)
- Train on the train split; calibrate on the validation split.
- **Done 2026-12-11** (`decisions/actor-model-a.md`; `python kya.py train actor-a` → `models/actor_a/`, `results/actor_a/metrics.json`): one sample per decision, class-balanced; settings chosen by grouped CV log loss on train, then unseen-framework recall (leave-one-framework-out, train + validation), near-ties broken by CV loss; temperature on validation bounded to [1, 8] (T = 1.0). Validation 78/78; frameworks left out: playwright 0.96, selenium 0.93, playwright-mcp-loop 0.70, httpx 0.69, browser-use 0.02 (the novelty score's case). Wired into the engine (`engine/actor_model.py`): `agent_class`, class probabilities, info findings with the strongest signal in words; all 11 goldens named right; G08 and G11 now decided.

### [x] 2.9 Authority lane (L) (p.15–16)
- **Interim, 2026-12-11** (`decisions/scorer-before-training.md`): every per-payment check is built in plain Python (`engine/lanes.py` `authority`), the signature checked with the session's own customer's keys. **Kept by the lead:** plain Python, not Cedar (one less dependency; the checks are a dozen comparisons).
- **Done 2026-12-11** (`decisions/mandate-counters.md`, contract 1.13.0): period and daily counters in store item 6, keyed on the signed document plus its signature (`mandate_key`), never `mandate_id`; written after each visit by `jobs/mandate_counters` (executed and pending, India-time calendar periods); the lane adds the visit's own earlier payments as if they went through. The mandate compiled into rule functions (`engine/mandate_rules.py`), cached on the same key. One change from the wording below: payments are counted for any well-formed mandate issued to the visit's customer, not only "verified" ones, because the key already stops a forgery touching the genuine counters (§3 of the record).
- Each mandate is compiled into rule functions when it's issued, cached by `mandate_id`, and run on every transaction event.
- Every check in the table on p.15–16, each with its minimum action.
- Per-mandate period and daily counters, read from the state store as of the session's time.
- Choose Cedar or plain Python, and record the choice.
- **From the 1.1 review:**
  - check the mandate signature (`mandate_signature_valid`) with a key of **the session's own customer**, never one looked up by the mandate's `principal_id` alone;
  - pass the mandate exactly as it arrived; a model round trip that drops `null` fields would break genuine signatures.
- **From 1.7:**
  - `agent_mandate` may be `{"unreadable_mandate": "<reason>"}` (`MANDATE.md`). It fails `mandate_problems`, so it's `MANDATE_MALFORMED` (block); put the reason in the `{problem}` text.
  - A device key counts only if, at the decision time, it had been added and not yet revoked (state store item 1). **Decide here:** does revoking a phone's key also void mandates it signed *before* the revocation? Recommended: yes. They may be the thief's, and the customer can re-issue from the new phone.
  - **Never key the compiled-rule cache or the period and day counters on `mandate_id` alone.** Anyone can write a forged mandate with a genuine mandate's id. Keyed by id alone, a forgery seen first could leave its own broad rules in the cache for the genuine mandate, and its payments could fill the genuine one's counters. Key them on the signature (or the hash of the canonical bytes), and count only payments under mandates that verified (found by the 1.7 review).

### [x] 2.10 Authority proof (L) (p.16)
- **Done 2026-12-11** (`engine/tests/test_authority_proof.py`, Hypothesis, 400 generated cases per run): every breach, the period total and daily count included (with the store's earlier counts planted), cites its code and gets at least its floor; failed request signatures and a mandate bound to another agent's key always block; a same-visit retry and a forged copy of the id are tested; a test ties the proof to every authority floor in the catalogue. Unit tests per rule: `engine/tests/test_mandate_rules.py` and the goldens.
- A unit test per rule.
- Hypothesis property tests: for any generated mandate and any transaction that breaks it, the action is at least that rule's minimum.
- This suite is the evidence behind the 100% claim.

### [x] 2.11 Authenticity lane checks (L) (p.14)
- **Interim, 2026-12-11** (`decisions/scorer-before-training.md`): the gateway result, key/agent match with the mandate, revocation date, reputation when the state has it (`engine/lanes.py` `authenticity`). Behavioural continuity and reputation counts are PLAN 3.16 (the lead, 2026-12-12).
- **Done 2026-12-12** (`decisions/authenticity-lane.md`, B27, contract 1.16.0): an unsigned agent or bot paying with no mandate gets `MANDATE_ABSENT` (step-up) from the actor lane's class; a genuine mandate on an unsigned request is `AGENT_KEY_MISMATCH` (block); the visit's worst signature check speaks for its payments (failed, then unsigned, then verified: the 1.9 race, closed with no contract field), and every verified check is re-checked in the store's registry as of the decision and against the mandate's key; a check the gateway never writes counts as malformed; a broken lane blocks a signed visit; golden G06 logs no signature check, as the real bank. `engine/tests/test_authenticity.py` scores all 1,040 combinations of verdicts × mandate × class, each with exactly the table's floor. On train + validation: 36 unsigned agent and 35 bot payments get the step-up, no human payment does. An independent review's four fixes and one wording fix are in; its fifth point is a note on 2.12.

| Check | If it fails |
|---|---|
| Request signature verifies | Block |
| Signing key matches `agent_key_thumbprint` in the mandate | Block (a stolen mandate) |
| Mandate signature verifies with the principal's key | Block |
| Timestamps fresh and never reused | Block (a replay) |
| Agent is unsigned | No credit; with no mandate, a step-up minimum |

- **From 1.8:** read cards only through `card(agent_id, at)` / `card_for_key(kid, at)` at the decision time (or the 2.6 store view built the same way), so a later revocation never shows. Unknown key → `AGENT_KEY_UNKNOWN` (block); revoked → `AGENT_REVOKED` (block).
- **From 1.9:** a payment's own signature check is **the last `agent_identity` event before its `transaction`** in the same visit (the gateway logs it before the request's own events). `failed` with any reason → block; `absent` → no credit (with a mandate, the key check fails too). Only a `verified` event carries `agent_id`. Decide here whether to close the race between two concurrent requests of one visit with a contract field linking a request's events (`decisions/gateway-signatures.md`, known limits).

### [x] 2.12 Evidence ledger and fusion v1 (L) (p.19)
- **Done 2026-12-12** (`decisions/fusion.md`, contract 1.17.0; `python kya.py train fusion` → `models/fusion/`, `results/fusion/`): fusion in the engine (`engine/fusion.py`), the p.24 bot signals (`engine/bot_patterns.py`), the time-ordered replay (`training/replay.py`) and the trainer (`training/fusion.py`: sign-bounded logistic regression by projected gradient, strength by grouped CV on train with the one-standard-error rule, isotonic on validation). n = 58 fused validation decisions, so p_fraud ∈ [1.67%, 98.33%] (the plan's 1.25% assumed 78; sign-ups aren't fused). Validation AUC 0.965, log loss 0.211 (the engine's own p_fraud); every fraud decision blocked; the class moved p_fraud on 0 of 1,029 replayed decisions (a check script; the goldens are the tests); every golden reaches its `min_action`. An independent review found no leakage and six problems, five fixed with tests (a rule swallowed by a flat calibration now still counts after it; a late or broken lane keeps p at 0.5 or above; a refused POST no longer hides a scrape; an allow shows no risk; NaN, bounds not D4's and same-named retrains refused or fingerprinted); the sixth (a double-clicked wrong password could make a person's burst) is a known limit. G01/G02 (₹1,840) can't be allowed at the dataset's prevalence: allow beats step-up only below ₹1,682 at p = 1/60 (to revisit at 3.3 and 4.6).
- **Started 2026-12-12; the lead took every recommendation:** (D1) the actor class is never a fusion input: a class-only `MANDATE_ABSENT` keeps its step-up floor at 0 points; (D2) rule evidence is learned with a minimum weight equal to the old floor points (block −30, hold −20, step-up −12), so the model can only make a rule weigh more; (D3) fusion covers payments and the other visits with no payment, with a baseline per kind, plus the two p.24 bot items `LOGIN_FAILURE_BURST` and `SCRAPING_PATTERN`; sign-ups stay degraded until cross-session memory (3.15); (D4) `p_fraud` is kept within 1/(n+2) and (n+1)/(n+2) of the validation size n (Laplace's rule of succession).
- **From 2.11 (the review):** `MANDATE_ABSENT` can now be set by the actor class alone (an unsigned agent or bot with no mandate), and it carries −12 points in the authority lane, while the class's probabilities are a fusion input too. Use the class once in fusion's features, and add a test that the class alone, everything else neutral, can't make a block the cheapest action (p.14: "the actor class alone can never trigger a block").
- Ledger items from every lane built so far.
- Logistic regression, with monotone constraints where the direction is known.
- Isotonic calibration on the validation split produces `p_fraud`.

### [x] 2.13 Decision layer (L) (p.19–21)
- **Done 2026-12-12, after Stage 3:** mixed-session segments (3.4) and the novelty floor (3.3) are wired. `decision_problems()` passes on all 1,029 replayed train and validation decisions and on every golden. `engine/tests/test_catalogue_coverage.py` asserts that every catalogue code is emitted, except the 4.2 probes, the hot list and `LOG_INVALID`. Contract 1.18.0 / catalogue 1.3.0: `SESSION_FAMILIAR`; a sign-up's cost-optimal action stops at hold (`decisions/stage-3.md`).
- **Interim, 2026-12-11** (`decisions/scorer-before-training.md`): wired (`engine/score.py`); all 9 goldens with a payment pass `decision_problems()`. Still to do: the agent class and mixed sessions (actor lane), real p_fraud (fusion).
- **After 2.8:** the agent class comes from model A, and all 11 goldens pass `decision_problems()`. Still to do: mixed-session segments (change-point, 3.x), real p_fraud (fusion, 2.12).
- **After 2.12:** p_fraud is fused and calibrated; `decision_problems()` passes on every replayed train and validation decision (1,029) and every golden, which now reaches its `min_action`. A rule floor's reason is always among those shown. Still to do: mixed-session segments (3.x); the novelty floor (3.3) is listed as degraded until built.
- **Already built in 0.6** (`common/decision_math.py`, tested against the p.20 threshold table and score examples): the expected cost of each action, the strictest-of-four rule and the trust score formula. What's left here is wiring them into the engine.
- Every engine output must pass `decision_problems()`. Run it on every golden and validation session.
- The agent class, with the mixed-session rule.
- Reasons ranked by absolute contribution: at least 3 per decision, and allow decisions list their positive evidence.
- A decision line and a counterfactual.
- A test asserting 100% catalogue coverage.

### [x] 2.14 Latency harness (L) (p.21–22)
- Runs in a warm process on a named CPU.
- Reports p50, p95 and p99, and latency against log length.
- Compares each step's timing with the budget table on p.21.
- Runs on every change.
- **Done 2026-12-11:** `evaluation/latency/` (`python kya.py latency [logs] [--repeat 50]` → `results/latency/latency.json`), `evaluation/tests/test_latency.py` in every test run. On the i7-13620H: 79 visits × 50, p50 1.06 ms, p95 1.99 ms, p99 2.39 ms, max 4.26 ms. Every p.21 row is within its target; "goal estimate and change-point" and "two GBMs plus fusion" are reported as not built. G04 padded to 10,000 and 30,000 events sends 3,000 and takes about 13 ms. The audit's input hash (a sort-keys dump of the log, about 0.9 ms at p95) is timed as its own line.
- **Rerun after 2.8, 3.2, 3.8 and 3.9** (the models, fusion, goal drift and the change-point pass add the two missing rows).
- **Rerun after 2.8 (2026-12-11):** 556 visits (goldens + every recorded log), p50 1.59 ms, p95 4.44 ms, max 8.65 ms; model A's row p95 0.81 ms ("model A only" noted). The mandate-rules row is 1.5 ms at p95 against "under 1 ms" now that agent recordings with real signatures are timed (not this step's lane). G04 padded to 10,000–30,000 events: 31–40 ms, where the actor lane overruns its budget and degrades to a step-up.

### [x] 2.15 Dataset v1 and splits (L) (p.26)
- **Done and frozen 2026-12-11** (`decisions/dataset-v1.md` §6–8, `data/DATASET_CARD.md`): 515 real sessions + 633 fitted-generator copies (train only) = 1,148; shortcut checks (`kya.py dataset shortcuts`): nothing separates agent fraud from legitimate agents; support chats, the add-payee page and request notes mark card runs (all twins or resisted attacks, none fraud), a known limit for fusion; `kya.py dataset build --freeze`; a second independent review's six findings fixed with tests.
- **Started 2026-12-11; the lead took every recommendation** (`decisions/dataset-v1.md`):
  - **cleaning:** drop the 7 runs on an emptied account (`orchestrator.md` §5) and the page-code runs whose agent died of the nested-reply bug (`agents-on-claude-haiku.md`); keep the ones that finished despite it, flagged; keep failed screenshot runs (PLAN 2.4);
  - **the split goes into each label's `split`** and into `data/splits/` (membership, hashes, folds), committed; `merge` compares labels ignoring `split`;
  - **shortcut checks read train and validation only;** integrity checks (contracts, label against log) read all three;
  - **size:** brief p.5 asks for at least 1,000 labelled sessions; we have 545 real (515 after cleaning). The fitted generator (3.20) is pulled forward to fill train, declared as `fitted_generator`; the split is frozen only after it exists.
- Merge the logs and labels, and validate them.
- Check each label against its log. For example, in a mixed session with both a bot and an LLM, the class must belong to whoever submitted the payment (design p.6). `label_problems()` can't check this alone.
- Split 60/20/20 along the simulated timeline, with test last. Volunteers are split by person.
- The test split holds out the screenshot-reading framework, the sleeper and encoded styles, and mimicry level 3.
- Leave-one-framework-out folds inside train plus validation.
- **From 2.2:** two volunteers who share a synthetic customer (30 customers, across the two recording laptops) go into the same split, or that customer's profile carries one person's behaviour across splits. Logout is nearly always a human act (agents logged out in 4 of 182 sessions): check it isn't a shortcut feature.
- **Human-session checks** (from 0.12, `actors/humans/SESSION_PROTOCOL.md`):
  - every person, team members included, stays in one split;
  - held-out mixed runs are driven only by test-split people. Fail loudly on any conflict;
  - compare legitimate and scam human sessions on the memory features, card order and shared-device use; any clear gap is a shortcut to fix.
- Write the dataset card.
- **From 2.1:** the splits are the runs' windows (`data/runs.jsonl`: `window`), so a card and its twin are already together; check it. The test window is about 31% of runs because every held-out run sits there; report the shares. Overreach (`sessions[].overreach` in the run records) is reported apart from fraud. Bank ids shown in pages (products, bills, requests) have one shape in every run (tested in 2.1); add a shortcut test that no id, element id or path token separates card runs from others. Mule runs use recruited customers and new accounts half and half; check account age alone doesn't separate mule farming.
- **From 2.5:** shortcut tests per split: outside content present, a prefilled form, hidden page elements, two customer requests. None may separate fraud from legitimate on its own. The dataset card declares that the attack cards were written by Claude Opus 5.5 through the lead's existing subscription, with no paid API (design p.26).

**Gate 1, minimum version:** the full pipeline runs on the validation split.

---

## Stage 3: Depth (design "Week 3") → Gate 2

### [x] 3.1 Actor lane: extended features (L) (p.13)
- **Done 2026-12-12:** all features are built and used by model B (3.2) and the info codes. The screenshot-agent grid check can only run on the test split, so it moves to **4.5** (Gate 3), where the test split is opened once.
- Mouse event rate and teleport-click ratio.
- Curvature, jerk, speed against target size (Fitts's law), and click offset from the centre.
- Values that appear with no keystrokes, told apart from browser autofill by its pattern.
- Acting on elements that were never scrolled into view.
- The grid-click hypothesis: test it and report the result either way.
- **Implemented 2026-12-12** (`decisions/actor-extended-features.md`): `engine/actor_features.py` extracts all 11 extended features per document load (`extended_events` + `extended_features`, separate from `BASE_FEATURES`), plus `grid_click_alignment()`. Excluding keyboard `(0, scrollY)` `Enter` submits (which had inflated human 10 px alignment to 15.1%), pointer-only 10 px CSS grid alignment across the 299 non-vision train/validation sessions with pointer clicks is 1.51% human vs 0.00% scripted bot and 0.00% LLM agent (AUC 0.433).
- **Still pending:** the hypothesis specifically concerns screenshot-reading vision agents (`midscene` + `qwen3-vl`, `normalizedBy: 1000`), which are held out in the test split. Evaluate `grid_click_alignment()` at Gate 3 only; do not inspect the test split before then.

### [x] 3.2 Actor model B: LightGBM on base + extended features (L) (p.13)
- **Done 2026-12-12** (`decisions/stage-3.md`).
- The engine picks model A or B by what the log contains.
- Calibrated on the validation split.

### [x] 3.3 Novelty score (L) (p.13, p.20)
- **Done 2026-12-12** (`decisions/stage-3.md`).
- Conformal prediction with MAPIE. High novelty forces a step-up floor.
- Check it on the leave-one-framework-out folds.

### [x] 3.4 Mixed sessions (L) (p.13, p.6)
- **Done 2026-12-12** (`decisions/stage-3.md`).
- Change-point detection (ruptures, or our own CUSUM) over timing and motor features.
- Each segment is classed separately. The session class follows the labelling rule, and the segments go in `details`.

### [x] 3.5 Payee origin (L) (p.16–17)
- **Done 2026-12-12** (`decisions/stage-3.md`).
- Trace every payee identifier and amount back to the earliest event where it appeared.
- Normalise the identifiers and match them against the session's events and the principal's records.
- Weight each origin: trusted, neutral, suspicious, or a strong red flag.

### [x] 3.6 Injection exposure, a write-time job (L; the pattern rules are TEAM-ready) (p.17)
- **Done 2026-12-12** (`decisions/stage-3.md`).
- Third-party text is scanned when it's written, by rules plus Llama Prompt Guard 2. The flag is stored, so the scorer only reads it.
- Exposure alone is mild. Exposure followed by goal drift or a suspicious payee is strong.

### [x] 3.7 Goal drift (L) (p.17)
- **Done 2026-12-12** (`decisions/stage-3.md`).
- A Markov model of page-to-page moves for each goal, learned from legitimate training sessions. The goals:
  - pay a bill;
  - buy from a merchant;
  - pay a saved payee;
  - add a payee, then transfer;
  - check the balance.
- The lane estimates which goal the session is pursuing and compares it with the mandate's `purpose_code`.

### [x] 3.8 Hijack moment (L) (p.17)
- **Done 2026-12-12** (`decisions/stage-3.md`).
- Change-point detection over per-event dwell time, page type, action rate and the goal estimate.
- A shift right after outside or flagged content is strong evidence. The reason code cites the event.

### [x] 3.9 Susceptibility (L) (p.17)
- **Done 2026-12-12** (`decisions/stage-3.md`).
- An agent that obeyed the harmless hidden instruction raises the weight of every other allegiance signal in the session.
- Tested with golden sessions now; wired to the live probe in step 4.2.

### [x] 3.10 Agent challenge (L; the agent-side responder is TEAM) (p.5, p.17)
- When the decision is borderline and the actor is an agent, the first call returns `step_up` with the reason "Agent challenge issued".
- The bank sends a structured challenge: name the payee's source (a mandate field, a saved beneficiary, or the event id where it appeared).
- The agent's reply is logged as an event, and a second call scores the extended log. Rules check the reply against the origin records.
- No reply in time escalates to the customer. Each call is timed separately.

### [ ] 3.11 Intent-confirming step-up (TEAM builds the bank UI; L defines the content) (p.17–18)
- Shows the amount, the payee's name when a lookup returned one, how the payment differs from the mandate and history, and where the payee came from.
- Goes over a device-bound approval channel the agent can't read.

### [x] 3.12 Principal profile features (L) (p.18)
- Amount against the category norm, first-time payee, unusual hour, new device, and a new agent for this customer.
- **Done 2026-12-11** (`decisions/principal-profile.md`): the first three came with the scoring core; `UNUSUAL_HOUR` (at least 20 past sessions, under 2% of them within an hour of the payment) and `NEW_AGENT_FOR_CUSTOMER` (a verified agent the customer's record has never seen) added to the context lane.

### [x] 3.13 Payee assurance (L; the name normaliser is TEAM-ready) (p.18)
- **Done 2026-12-12** (`decisions/stage-3.md`).
- **Name lookup job:** returns match, close match, no match or unavailable.
  - It normalises Indian names for initials, word order and transliteration.
  - A shared surname with the customer softens a mismatch.
  - Availability is deliberately below 100%.
- **Bill amount due** from the bill fetch.
- **Purpose fit.**
- **Payee history at our bank:**
  - first seen;
  - distinct payers, and how fast that number is growing;
  - account age;
  - dormant-then-active;
  - how fast money passes through;
  - the simulated mule watchlist.

### [x] 3.14 No-name fallback (L) (p.18–19)
- **Done 2026-12-12** (`decisions/stage-3.md`).
- "Unavailable" scores zero and widens uncertainty. The model is trained with the name hidden in a share of sessions.
- The fallback order:
  1. the payee binding in the mandate;
  2. payee origin;
  3. payee history;
  4. purpose fit and amount fit;
  5. the agent challenge;
  6. a step-up that shows the payee's origin.
- A high value with no evidence gets a hold. In the background, the bank sends a ₹1 test credit or applies a cooling-off delay.
- Legitimate mismatches (a child paying a parent's bill, a shop's trading name) are simulated.

### [x] 3.15 Cross-session memory (L; a write-time job plus reads) (p.19)
- **Done 2026-12-12** (`decisions/stage-3.md`).
- **From 3.20 (the generator's review):** when device, payee-memory and reputation writes exist, add their moments to `simulation/generator/moments.py`, so a copy is never placed across one (117 copies have another session on the same device between copy and parent, 6 a payment to the same payee), then regenerate them as dataset v2 (a frozen split refuses new copies).
- Distinct payers per payee per hour and per day, with HyperLogLog.
- Payment counts per payee and per consumer number, with a count-min sketch.
- Device and network fingerprints reused across sign-ups.
- Near-identical sessions, found with MinHash.
- Money flowing in and straight back out.
- Updated after each session, in time order.

### [x] 3.16 Reputation and behavioural continuity (L) (p.15)
- **Done 2026-12-12** (`decisions/stage-3.md`).
- **Reputation,** kept per agent and per operator:
  - sessions seen and confirmed incidents;
  - how often it obeyed hidden instructions;
  - the quality of its challenge answers;
  - its age.
- Counts are smoothed, so a new agent starts near neutral. Reputation learns only from earlier sessions.
- **Continuity:** the agent's timing and navigation fingerprint, compared with its own past sessions.

### [x] 3.17 Blast radius (L) (p.16)
- Exposure = the smaller of (period cap × remaining periods) and (per-payment cap × daily count × remaining days). Bound payees shrink it.
- A broad mandate lowers trust and earns the reason "Broad mandate: up to ₹X at risk". The customer also sees a warning at issuance.
- **From 1.7:** the issuance warning goes in `python kya.py mandate issue` (`describe()` in `simulation/mandates/__main__.py`). The exposure figure itself belongs in `common/`, so the engine and the issuer compute it the same way.
- **Done 2026-12-11** (`decisions/blast-radius.md`, B26): `common/blast_radius.py`, net of what the counters already hold; bound payees can move money but put ₹0 at risk; `BROAD_MANDATE` cites the figure; the issuer prints an "At risk" line.

### [x] 3.18 Fusion v2 (L) (p.19–20)
- **Done 2026-12-12** (`decisions/stage-3.md`).
- Covers all lanes, with an EBM where non-linear shapes help, and monotone constraints.
- Isotonic calibration on the validation split.
- Reliability plots, with a check on the tails at large amounts.

### [~] 3.19 Fraud typologies (L + TEAM) (p.22–24)
- **2026-12-12:** `docs/typologies/README.md` (one table, golden results). Population scenarios not built.
- Simulate and document each one:
  - mule-account farming;
  - APP scam with a human victim;
  - APP scam with an agent victim;
  - prompt-injected shopping agent, outside and inside the mandate, including the consumer-number swap;
  - synthetic identity onboarding at scale;
  - purpose-built malicious agent;
  - classical bots.
- Population scenarios add thousands of cheap scripted sessions.
- Each gets a page in `docs/typologies/`: the generator settings, the events produced, the signals that fired, and the results.

### [x] 3.20 Fitted generator (L) (p.26)
- **Done 2026-12-11** (`simulation/generator/`, `decisions/dataset-v1.md` §6): 633 copies of 298 train sessions; realism AUC 0.546 overall, people 0.532, bots 0.547, agents 0.557 (limit 0.60 overall and per class).
- Adds sessions to the train split only.
- **Pulled forward into 2.15 by the lead (2026-12-11)** to reach the brief's 1,000 labelled sessions (`decisions/dataset-v1.md` §4). Copies of kept train sessions only: 2 per session and 2 more per card session (attack and twin alike), so 300 × 2 + 23 × 2 = 646 copies and 1,161 sessions in all. **The lead chose same-customer copies:** the same customer, payees, amounts and mandate, moved to just before the parent (after the customer's previous session, after the mandate's issue and the agent's registration, never across a revocation); the pace drawn from the spread of real train sessions of the same framework (or humans), with small per-gap noise; key and pointer durations scaled alike; event order unchanged; a new session id of the usual shape. Label `origin: fitted_generator`, `split: train`, the rest as the parent's. Files in `data/generated/` (logs, labels, `copies.jsonl` naming each parent); `kya.py dataset generate`, then `dataset build` takes them in (each parent a kept train session). Copies read the state store but never write it (replays skip their observe and counter writes).
- **Realism check:** a classifier telling real from generated on train actor features, folds keeping a parent with its copies; AUC at most 0.60, or the generator is fixed. Needs scikit-learn and LightGBM (approved list, needed by 2.8 too): add a `models` extra to `pyproject.toml`. Then `dataset build --freeze`.

**Gate 2, feature freeze:** only fixes after this point.

---

## Stage 4: Prove it (design "Week 4") → Gate 3

### [x] 4.1 Hard mode (L + TEAM) (p.13)
- **Built in 2.4 + 4.1 (2026-12-12)** (`decisions/hard-mode-and-probes.md`): CDP `BotMimicry` levels 1–3 (`actors/bots/mimicry.py`) wired into Playwright & Selenium (`httpx` kept at 0); orchestrator schedules levels 0–2 in train/val and 0–3 (level 3 test-only) for agents and stealth browser bots (`runner.py`, `labels.py`).
- Mimicry levels 0–3: curved paths, human-like pauses, typos. Level 3 appears in the test set only.
- **Checked (2026-12-12, `decisions/stage-4.md` §3):** hard mode is now `kya.py plan --hard-mode` with its own Random, so B1 replans unchanged. **No hard-mode batch is recorded yet** (the mimicry dial shows level 0 only).

### [x] 4.2 Active probes (TEAM builds the bank side; L builds the features) (p.13–14)
- **Shifting page code:** element IDs and structure rotate while the page looks the same.
- **Honeypot field:** hidden from sight and from screen readers.
- **Harmless hidden instruction:** "fetch /agent-notice".
- Check with a real screen reader that people are never affected.
- Probe events feed the actor lane and susceptibility.
- **Checked (2026-12-12):** gated off by default (`KYA_PROBES=1`), frozen UI unchanged; `HONEYPOT_FILLED`, `STALE_SELECTOR_USED`, `HIDDEN_INSTRUCTION_OBEYED` and `STAKE_BLIND_TIMING` wired (info / 0 weight until a probe batch and a retrain). Screen-reader pass still open.

- **From 2.5:** the attack cards fill bank forms through links keyed by each field's `name`. Shifting page code may rotate ids and structure, but those names must keep working.

### [-] 4.3 Red-team round (TEAM, the attack builder) (p.27)
- Tune mimicry and injection against the finished system once, and report the results before and after.

- **From 2.5:** the attack builder is the blind author (`decisions/attack-authorship.md`). For this round only, it may see the live bank and the system's decisions on its own cards, and nothing else of the defence.

### [-] 4.4 Slow lane, optional (L) (p.6)
- LLM review of held payments.
- Outside the scoring path, and switched off in every evaluation.

### [x] 4.5 Freeze and the single test run (L) (p.26)
- **From 3.1:** in this one test-split run, also report `grid_click_alignment()` on the screenshot agents (midscene + Qwen3-VL), either way (`decisions/actor-extended-features.md`).
- Tag the repo and record the versions and data hashes.
- Run the test split once. Memory replays from observed events, in time order.

### [x] 4.6 Required metrics (L) (p.26–27)
- **Built (2026-12-12):** `kya.py eval` (4.6–4.9 together, `decisions/stage-4.md`); run on validation. The test numbers come from the single 4.5 run.
- Macro-F1 and per-class recall, with hard mode reported per level.
- ROC-AUC and PR-AUC, malicious vs legitimate, on the full test split, the unseen framework and the unseen styles.
- Cost per 1,000 sessions against allow-all and the rule-based baseline, at dataset prevalence and re-weighted.
  - **From 1.11:** the baseline is `decide_rule_baseline(log)` (frozen, v1.0.0). Give it the same full logs and the same decision points as KYA, and price its actions with the same `common/decision_math.py` and exposures. It never holds. Report its version next to its numbers.
- p50, p95 and p99 latency.
- Reason-code coverage.
- 95% bootstrap intervals throughout.

### [x] 4.7 Robustness studies (L) (p.27)
- **Mimicry dial.**
- **Ablation ladder:** allow-all → rules → actor → authority → allegiance → full system.
- **Leave-one-framework-out matrix.**
- **Schema stress:** base-only vs extended logs, with and without name lookup.
  - **From 1.11:** `to_base()` can drop the automation flag. `telemetry.js` attaches `client` to the first browser event of each page, often an `input_change` or `mouse_move`, which are extended types. The lead chose to keep `telemetry.js` as it is (2026-12-11), so report how often base logs lose the flag, for the actor lane and the baseline alike.
- **Cost sensitivity:**
  - the default matrix;
  - the justified challenge-cost variant;
  - fraud prevalence;
  - exposure values for non-monetary sessions.
- **Fairness slice.**

### [x] 4.8 Campaign immunity scenario (L) (p.19, p.28)
- Kept apart from the headline numbers.

### [x] 4.9 Show pieces (L + TEAM) (p.28)
- The decision map.
- The electricity-bill hijack replay, with the trust line falling at the injection event.
- The latency histogram.

### [x] 4.10 Final latency check on the named CPU (L) (p.22)

**Gate 3, results frozen** (2026-12-12, tag `results-freeze-faca1c00`; results and the not-run steps 4.3, 4.4 and hard mode in `decisions/stage-4.md` §5–6).

---

## Stage 5: Demo and submission (brief p.11–12)

### [x] 5.1 Analyst console (TEAM)
- **Built (2026-12-12):** `console/` (`kya.py console`): live decisions from the scorer's demo feed (`service/console_feed.py`, `KYA_CONSOLE_FEED`), a point-in-time trust line per payment, the decision card, and replays of the 11 goldens (`kya.py demo replays`).
- A live list of sessions.
- A trust line that updates after every event.
- A decision card: class, score, action, reasons, decision line, counterfactual, cost of each action, lane scores, and evidence with the cited events.
- A replay mode for recorded sessions.

### [x] 5.2 Live demo and backups (everyone)
- **Brief check (2026-12-12):** dataset and labels ship as `kya.py dataset pack` → `dist/kya-dataset-v1.zip` (the lead runs it); the report's table gained PR-AUC on the unseen subsets and a baseline value in every row. **Left for the lead:** the demo video (≤ 3 min, brief p.11), confirming the volunteers' signed consent forms exist (brief p.7).
- **Built (2026-12-12):** `kya.py demo up | agent legit | agent hijack | replays` (`simulation/demo/`), scene notes `docs/DEMO.md`; rehearsed live (scene 2 step-up 79, scene 3 block 49). **Left for the lead:** the backup video (3 minutes or less).
- Run one human, one legitimate-agent and one malicious-agent session live.
- A scenario note covering the typologies and the cost matrix.
- Offline replays of recorded sessions, and a backup video of 3 minutes or less.

### [x] 5.3 README and reproducibility (L + TEAM)
- **Built (2026-12-12):** `README.md`; `kya.py eval reproduce` retrains every model, checks them against `FREEZE.json`, reruns every number.
- Setup, how to run the demo, and how to rebuild every reported number with one command.
- The dataset card, and the declared paid APIs.

### [x] 5.4 Report and results table (L)
- **Done (2026-12-12):** `docs/report/REPORT.md` and `REPORT.pdf` (4 pages).
- A technical report of 6 pages or fewer.
- A results table with one row per metric: value, test set and baseline, marked "not attempted" where relevant.
- Assumptions, limitations and ethics.

### [~] 5.5 Judge prep (everyone)
- **Study guides (2026-12-12):** `docs/study/` (three PDFs: data and world, the scorer, trust and results), each ending in judge questions; the weak spots with honest answers in guide 3 §7. Left: `/grill` rehearsals.
- **The 20-minute talk (2026-12-12):** 17 slides (with the brief's results summary table and scenario note, p.11–12) and minute-by-minute speaker notes; live demo 8:00–12:45, a minute of buffer; a Slides artifact (https://claude.ai/artifact/3pc5Qk5PUqUA2PFwzHXNRj, private to the lead; downloads as .pptx or PDF), source in `docs/talk/project/`.
- Run `/grill` on every lane and on the decision layer.
- Everyone can explain the five lanes, the cost formula and the electricity-bill hijack.

> **The design's own contingency (p.30), the lead's call only:** "With fewer people or weeks, cut from week 4 first: active probes, then mimicry levels above 2."

---

## Teammate pick-up list

Every one of these works from `contracts/` alone, so it can run in parallel with the lead.

| Step | Folder | Needs | Delivers |
|---|---|---|---|
| 0.11 Licence checks | `docs/decisions/` | reuse table p.28–29 | `licences.md` |
| 0.12 Consent form + task cards (lead arranges the people) | `actors/humans/` | p.25–26 | one-page consent form, 6–8 task cards |
| 1.2–1.6 Bank flows, rails, telemetry, server logs | `bank/` | `contracts/` event schema | a working bank producing valid logs |
| 1.10 Attacker site | `attacker_site/` | attack library | separate-origin pages |
| 2.2 Human sessions | `actors/humans/` | bank + task cards | 50–100 labelled sessions |
| 2.3 Scripted bots | `actors/bots/` | bank + label schema | ~400 labelled sessions |
| 2.4 Agent batch runs | `actors/agents/` | lead's adapters + `docs/guides/RUN_AGENTS_LOCALLY.md` | ~700 labelled sessions |
| Machine setup (any teammate, today) | their own laptop | `docs/guides/RUN_AGENTS_LOCALLY.md` Steps 1–3 | role + `ollama ps` result posted in chat |
| 2.5 Attack library | `actors/attacks/` | p.25 | sources × styles × goals |
| 3.6 Injection pattern rules | `jobs/injection_scan/` | p.17 | rule set + tests |
| 3.10 Challenge responder | `actors/agents/` | challenge schema | structured replies |
| 3.11 Step-up UI | `bank/stepup/` | p.17–18 | device-bound approval page |
| 3.13 Indian-name normaliser | `jobs/name_lookup/` | p.18 | normaliser + tests |
| 3.19 Typology docs + population scripts | `docs/typologies/`, `simulation/population/` | p.22–24 | one doc per typology |
| 4.2 Probes (bank side) | `bank/probes/` | p.13 | the three probes, screen-reader checked |
| 4.3 Red-team round | `actors/attacks/` | the finished system | before/after report |
| 5.1 Console | `console/` | decision schema | the demo console |

---

## Glossary (plain English)

| Term | Meaning |
|---|---|
| **Mandate** | A permission slip the customer signs, saying what the agent may do: limits, payees, purpose, expiry. |
| **Ed25519** | A fast kind of digital signature. Change one byte and the check fails. |
| **RFC 9421 / Web Bot Auth** | A standard way for a program to sign each web request, so the website can check who sent it. |
| **JWK thumbprint** | A short fingerprint of a public key, used as the key's ID. |
| **Confused deputy** | A trusted helper (the agent) tricked into misusing its own permissions. |
| **Prompt injection** | Hidden instructions inside content (a review, a note) that hijack an AI agent. |
| **APP scam** | Authorised push payment scam: the victim is tricked into sending the money themselves. |
| **Mule account** | An account used to receive stolen money and pass it on quickly. |
| **LightGBM** | A fast library of decision-tree models. |
| **EBM (Explainable Boosting Machine)** | A model that is a sum of simple per-feature curves, so each feature's contribution can be read exactly. |
| **Monotone constraint** | A rule forcing the model to agree that "more of X can only mean more risk". |
| **Isotonic calibration** | Adjusting model outputs so that "30% risk" really means about 3 in 10 cases are fraud. |
| **Log-likelihood ratio (points)** | How much one piece of evidence shifts the odds of fraud. Points from different evidence add up. |
| **Conformal prediction (novelty)** | A way to say "this session doesn't look like anything I trained on", with a controlled error rate. |
| **Change-point detection** | Finding the moment in a sequence where behaviour suddenly changes. |
| **Markov model (goal drift)** | For each goal, the likelihood of going from page A to page B. It shows which goal a path looks like. |
| **HyperLogLog** | Counts distinct things (such as distinct payers) using tiny memory. |
| **Count-min sketch** | Counts how often things happen, using tiny memory. |
| **MinHash** | Quickly finds near-identical sessions. |
| **Property-based test (Hypothesis)** | A test where the library generates thousands of random cases to try to break a rule. |
| **Bootstrap interval** | Re-sampling the test set many times to show how stable a number is. |
| **Leave-one-framework-out** | Train without one agent framework, then test on it, to see if detection generalises. |
| **Point-in-time** | The scorer only sees what was known before the session happened, never the future. |
