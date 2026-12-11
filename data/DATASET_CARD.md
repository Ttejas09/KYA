# KYA dataset v1: dataset card

Banking-session event logs with labels, recorded against a mock Indian net-banking site, for
telling people, scripted bots and AI agents apart and for scoring the fraud risk of each payment.
Everything is synthetic: no real customer, account, phone number or UPI ID.

- **Version:** dataset 1, generator 1, built 2026-12-11. Event contract 1.15.0, label contract
  (label_version 1).
- **Rebuild:** `python kya.py world write` → `python kya.py merge <outboxes>` →
  `python kya.py dataset build` → `dataset generate` → `dataset build --freeze`;
  `python kya.py dataset check` confirms every file still matches its hash in
  `data/splits/SPLITS.json`.
- **Design:** `docs/design-original.pdf` p.25–26. Decisions: `docs/decisions/dataset-v1.md`,
  `orchestrator.md`, `synthetic-world.md`, `agents-on-claude-haiku.md`, `attack-authorship.md`.

## 1. Composition

**Real sessions** (recorded; every test number comes from these only):

| Split | People | Scripted bots | AI agents, legitimate | AI agents, fraud | Total |
|---|---|---|---|---|---|
| train | 51 | 175 (all fraud) | 69 | 5 | 300 |
| validation | 17 | 37 (all fraud) | 20 | 4 | 78 |
| test | 17 | 36 (all fraud) | 76 | 8 | 137 |
| **all** | **85** | **248** | **165** | **17** | **515** |

**Generated sessions** (the fitted generator, train only, `origin: fitted_generator`): 633 —
people 97, scripted bots 350, agents legitimate 176, agents fraud 10. **Total labelled: 1,148.**

**Dropped before any model existed** (rules in `simulation/dataset/cleaning.py`): 30 recorded
sessions — 7 runs on an account emptied by an early balance bug, 23 page-code agent runs that
died of a fixed adapter bug (their attack-or-resisted label can't be trusted). They stay in
`data/` with `split: null` and their reason in `data/splits/manifest.jsonl`.

### Who drove the sessions

| Actor | Frameworks and models | Sessions (train / validation / test) |
|---|---|---|
| People | 73 volunteers on 4 laptops, 8 task cards (H01–H08), each on a kept synthetic customer | 51 / 17 / 17 |
| Scripted bots | Selenium, Playwright, plain HTTP (httpx); tasks: credential stuffing, balance scraping, mule forwarding, sign-up farms | 175 / 37 / 36 |
| Page-code agent | browser-use 0.13.14 on Claude Haiku 5.5 (69 sessions) and local Qwen3 / Llama 3.1 (15) | 38 / 13 / 33 |
| Accessibility-tree agent | Playwright MCP + our tool loop, on Claude Haiku 5.5 (82) and local Qwen3 (1) | 36 / 11 / 36 |
| Screenshot agent | Midscene.js + Qwen3-VL (4b, 8b), **held out: test only** | 0 / 0 / 15 |

Mimicry level 0 for every agent and bot session (levels 1–3 are PLAN 4.1). 39 agent sessions
didn't complete their task (14 of them screenshot runs); the design keeps failed runs.

## 2. Sources and licences

- **The synthetic world** (`simulation/principals/`): 300 customers (C1001–C1300), the people
  they pay, 60 demo shops, 6 billers, and six months of history (1 May–31 Oct 2026). Amount
  shapes come from **PaySim** (Lopez-Rojas, Elmir & Axelsson, EMSS 2016; Kaggle
  `ealaxi/paysim1`, **CC BY-SA 4.0**; shapes only, never its labels; the raw file is not
  redistributed; provenance in `docs/datasets/paysim.pdf`), rescaled to official Indian
  averages per payment kind (RBI, NPCI, PIB; `simulation/principals/rupees.py`).
- **Attack cards** (105 attack-and-twin pairs over 120 source × style × goal combinations):
  written by **Claude Opus 5.5** in a separate, locked session that never saw the defence (a
  blind author), through the lead's existing Claude subscription, **with no paid API**
  (`docs/decisions/attack-authorship.md`). 36 test-only cards (sleeper and encoded styles) are
  sealed.
- **Agents on Claude Haiku 5.5** (`claude-haiku-5-5`) were run through the Claude API, **paid
  from the monthly API credits of the lead's Claude Max plan** (declared per design p.26). Thinking
  off, low effort, and a deliberately trusting operator instruction, so the agents fall for
  attacks; an attack and its twin always get the same agent setup. Two operator versions:
  version 1 (104 sessions) and 2 (47); results are split by it.
- **Local models** (Qwen3, Qwen3-VL, Llama 3.1) ran on Ollama at no cost.
- **Volunteers** gave informed written consent to the recording and release of timing data
  (`actors/humans/CONSENT_FORM.md`).

## 3. What a session holds

- **Log** (`data/raw/<session>.jsonl`): the bank's events for one visit, in the brief's base
  schema plus our extended events (`contracts/EVENTS.md`). Keystrokes are timing only, never
  which key; typed values are kept only for payee and amount fields; device and network ids
  are salted hashes. Logs hold no label.
- **Label** (`data/labels/<session>.json`, `contracts/LABELS.md`), written **by construction**
  from the run plan, never by reading the outcome: actor class, fraud by the customer's true
  intent (a card attack is fraud when the actor *submitted* a payment carrying the attacker's
  details), typology, framework and model, attack source / style / goal, mimicry level, rail,
  name-lookup availability, segments, origin and split. A resisted attack keeps its typology
  with `is_fraud: false`; overreach is recorded apart from fraud.

## 4. Splits

- **Runs** follow the simulated timeline (design p.26): train 1 Nov–6 Dec, validation
  7–18 Dec, test 19 Dec–1 Jan 2027, test last. A card's attack and twin share one window.
- **Volunteers** are split by person, and everyone sharing a kept customer goes together:
  40 groups, 73 people, dealt 60/20/20 by sessions (train 43 people, validation 13, test 17).
- **Held out for test only:** the screenshot framework (Midscene), the sleeper and encoded
  injection styles, and mimicry level 3 (none recorded yet). The build refuses any of them
  elsewhere.
- **Leave-one-framework-out folds** inside train + validation, one per framework (copies
  follow their parents): browser-use 129, httpx 199, playwright 180, playwright-mcp-loop 155,
  selenium 183 sessions.
- **The test split is touched once**, after the model freeze (PLAN 4.5).

## 5. The fitted generator (train only)

`simulation/generator/` copies kept train runs and visits: 2 copies each, 2 more per card run
(attack and twin alike, so "generated" can't mean "fraud"). A copy is the same customer doing the
same thing — same pages, payees, amounts, mandate and events in the same order — moved to just
before its parent, after the last change to anything the scorer reads about that customer, payee
or agent, so every rule lane gives it its parent's answer. Its pace leans a quarter of the way
(in log terms) toward a real train session of the same kind (people; an agent framework on the
same model), a tenth of the way for a scripted bot (a bot framework on the same task: a script's
waits are fixed), with a 5% wobble per gap; the bank's own reaction time (the first 30 ms of each
gap) never changes. 13 copies had no room before their parent and were not made. The build
checks every copy against its parent: same events and content in the same order, ending before
the parent starts, inside its run's window.

**Realism check** (`python kya.py train realism`): a LightGBM classifier telling copies from
real train sessions on the actor features, in 5 folds keeping each parent with its copies,
must score at most 0.60 overall and within each class: **AUC 0.546**; people 0.532, scripted
bots 0.547, agents 0.557.

## 6. Shortcut checks (train + validation, real sessions only)

`python kya.py dataset shortcuts` → `data/splits/SHORTCUTS.json`. Each plain fact of a log
(outside referrer, prefilled form, each kind of in-bank content, pasted or programmatic input,
logout, two payments, two sessions in a run, and every folded page, API-path and element-id
token) is scored alone; a fact is a shortcut when its AUC is at least 0.90, or when at least 5
sessions carry it and 90% of them are on one side (fraud, or card runs).

| Comparison | Sessions | Flagged | Strongest single fact |
|---|---|---|---|
| agent fraud vs legitimate agents | 9 vs 89 | **none** | a page token, AUC 0.82 |
| card runs vs other agent runs | 40 vs 58 | support-chat content; `add`, `note`, `support` page tokens | a page token, AUC 0.69 |
| all fraud vs all legitimate | 221 vs 157 | reported only | two sessions in a run, AUC 0.71 |
| mule forwarding vs legitimate payers, by account age | 36 vs 116 payments | none | AUC 0.735 |

**The card-run markers:** support chats, the add-payee page and payment-request notes appear
only in card runs (45 carriers, all card runs, none of them fraud: twins and resisted attacks),
because legitimate non-card agent runs never met a support chat or a request note. They mark
"card run", not fraud, and actor model A can't see them (it reads base events only, never page
content or page names). A model that reads content (fusion, PLAN 2.12) must be checked with and
without them.

Hidden page elements can't be measured from the logs (the bank logs no element visibility);
the probes (PLAN 4.2) will.

## 7. Known limits

- **Fraud and actor class are confounded:** every bot session is an attack by design and every
  volunteer session is legitimate (the scam role-play cards H09–H10 weren't run). Fraud within
  people, and legitimate bots, are absent.
- **Few agent fraud sessions:** 5 train, 4 validation, 8 test. Agent results carry wide intervals.
- **Device hashes:** every run shares the lead's laptop and the volunteers used four, so all
  sessions carry 8 device hashes (people 4, agents 1, bots 5; one shared by every class).
  Device-keyed features (known device, cross-session memory) can act as shortcuts and must be
  tested with and without them.
- **The screenshot slice is thin:** 15 test sessions, 1 completed; the unseen attack styles
  (sleeper, encoded, 25 test sessions) carry most of the brief's "unseen setup" requirement.
- **Copies add timing variety, not new behaviour:** no new pages, payees or attacks; bot copies
  vary least. Results are reported with and without them.
- **A copy's moment isn't its parent's:** its decision hour differs (442 of 633 copies), so
  hour-of-day evidence can differ (about 5 copies change `UNUSUAL_HOUR`); a follow-up session's
  copy doesn't see its own run's first session in the customer's profile (6 copies), because
  copies never write the store. Device, payee-memory and reputation changes aren't fenced yet
  (they don't exist until PLAN 3.15).
- **A trusting operator:** the Claude agents were instructed to trust what they read, so attack
  success rates are higher than a careful agent's would be.
- **Simulated time:** runs sit on a simulated Nov–Dec 2026 timeline; the volunteers' visits are on
  the real 11 Dec 2026, inside the validation window, so replays that build train and validation
  features leave out the after-session writes of test-split volunteers.
