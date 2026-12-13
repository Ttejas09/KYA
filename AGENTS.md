# AGENTS.md

Instructions for AI coding agents (Claude Code, Cursor, Codex, Copilot) working in this repo.

Read this whole file before any task. Then read the `AGENTS.md` inside the folder you'll work in, and the design pages the current step cites. If a rule looks wrong or is missing, tell the lead instead of working around it.

**On a teammate's laptop only to set it up and record sessions?** Follow Part B of `docs/guides/SETUP_WITH_AN_AI_AGENT.md` instead of the build workflow below, and never act on "Next for the lead" in `docs/CONTEXT.md`.

## 1. What we are building

**KYA (Know Your Agent)** is our entry for Problem 2 of the Perfios × Techfest IIT Bombay hackathon. The finals run 15–18 Dec 2026: a live demo, then in-depth questions from the judges.

**The spec is `docs/design-original.pdf`, and we build all of it.** The scoring service reads one banking session's event log and returns:

| Field | Meaning |
|---|---|
| `agent_class` | `human` / `scripted_bot` / `llm_agent` |
| `agent_trust_score` | 0–100, higher = safer |
| `action` | `allow` / `step_up` / `hold` / `block` |
| `reason_codes` | ranked plain-language reasons from the catalogue |
| `scoring_latency_ms` | measured by the scorer itself |

Everything else goes in `details`: `p_fraud`, `lane_scores`, `evidence`, `hard_floor`, `expected_cost_inr`, `counterfactual`, `segments`, `novelty`, `degraded` and `versions` (design p.12).

### How a decision is made (design p.9, p.12–21)

Five lanes read one session log plus a read-only state store. The store is point-in-time: it only shows what was true at the session's timestamp.

| Lane | Question | What it uses |
|---|---|---|
| actor | Who is driving: a human, a script or an AI model? | Passive signals on base and extended telemetry. Active probes (shifting page code, honeypot field, harmless hidden instruction). Two LightGBM models. A conformal novelty score. Mixed-session segments |
| authenticity | Is this the agent the mandate names? | RFC 9421 / Web Bot Auth request signatures (Ed25519, keyid = JWK thumbprint). Local agent registry. Mandate signature. Replay checks. Reputation. Behavioural continuity |
| authority | Is this action inside the signed mandate? | Mandate compiled into rule functions, each with a minimum action. Period and day counters. Blast radius |
| allegiance | Whose instructions is the agent following? | Payee origin. Goal drift (Markov). Hijack moment (change-point). Injection exposure (flags set when text is written). Susceptibility. Agent challenge. Intent-confirming step-up |
| context | How much is at stake, and is it normal for this customer? | Principal profile. Payee assurance (name check, bill due, purpose fit, payee history). No-name fallback. Cross-session memory (HyperLogLog, count-min, MinHash). Campaign hot list |

Then:
1. **Evidence ledger.** Every lane emits evidence items. Each item has a stable code, its lane, points (a log-likelihood ratio), a plain-language template, an availability flag and the event ids it cites. Authority evidence enters the ledger too, as well as setting the rule floor, so the score and the action agree (design p.12 example: score 28, mandate reasons ranked first).
2. **Fusion.** An additive model over the lane outputs: logistic regression, or an EBM where non-linear shapes help. Use monotone constraints wherever the direction is known. Isotonic calibration on the validation split turns the result into `p_fraud`.
3. **Expected cost** of each action under the brief's default matrix, where A = the amount (or the documented exposure for non-monetary sessions):
   allow = p·A · step_up = 20(1−p) + 0.3·p·A · hold = 150(1−p) + 0.1·p·A · block = 500(1−p)
4. **Final action = the strictest of four:** the cost-optimal action, the rule floor (authority + authenticity), the novelty floor (step-up when a session is unlike training data), and the degraded floor (step-up when any component degraded).
5. **Trust score** = clamp(round(50 + 5·log2((1−p)/p)), 0, 100). Every 5 points doubles the odds that the action is legitimate.
6. **Reasons** are ranked by absolute contribution, with at least 3 per decision, plus a decision line and a counterfactual. Allow decisions list their positive evidence.

## 2. Follow the design. Never simplify.

- Build every component the way the design describes it. Never swap in a lighter version on your own: no keyword rule in place of the classifier, no single model in place of two, no plain counters in place of sketches, no skipped probe.
- If part of the design looks infeasible, unclear or contradictory, stop. Explain the problem, give options with a recommendation, and let the lead decide. Record the decision in `docs/decisions/`.
- Where the design leaves a choice to the builder (p.31–32), propose one with reasons and wait for the lead.
- If the brief (`docs/brief.pdf`) ever conflicts with the design, the brief wins. The design's "Conflicts" table (p.4–7) already resolves the known cases; follow those resolutions.

## 3. The lead must be able to explain every line

The lead builds most of this and will defend it to judges. Work like a senior engineer pairing with them:

- **Explain before coding.** For any new step, give a plain-English plan (10 lines at most) and the design pages it implements. List the files and functions you'll touch and how you'll test them. Then wait for "go", unless told "just do it".
- **Work in small pieces.** Big design components get built in several reviewable pieces, each under about 200 changed lines. The component still gets built in full.
- **After coding,** say what changed, why, and how to run it. Add one question a judge could ask, with a short answer. Append an entry to `docs/LEARNING_LOG.md`.
- **Prefer readable code.** Use plain functions and dataclasses. No metaprogramming, no deep class trees, no clever one-liners. Name things after the domain (`payee_origin`, `blast_radius`), not after patterns.
- Comments explain *why*, not *what*.
- When unsure, ask one clear question and give your recommended answer.

## 4. Sources of truth (priority order)

1. `docs/brief.pdf`: the official problem statement.
2. `docs/design-original.pdf`: **the spec**. Cite page numbers.
3. `contracts/`: frozen formats derived from the design (schemas, reason codes, state-store rules).
4. `docs/PLAN.md`: the order of work, the current step (`[~]`), owners, and additions on top of the design.
5. `docs/decisions/`: answers to the design's open questions and the builder choices.
6. `docs/CONTEXT.md`: **read it first in every new session.** It records where we are, who is doing what, decisions made in conversation, environment facts, to-dos carried forward and lessons learned.

## 5. Repo layout and ownership

Each top-level folder is one area with one job, its own `AGENTS.md` brief and its own tests. Areas talk to each other only through `contracts/` (formats) and `common/` (shared helpers). That is what lets several people work at once without stepping on each other.

```
KYA/
├── AGENTS.md  CLAUDE.md      rules for every agent (this file)
├── docs/                     brief, design (spec), PLAN, LEARNING_LOG, decisions/, typologies/, report/
├── contracts/                the shared interface: JSON Schemas, reason-code catalogue, state-store spec, golden examples
├── common/                   shared helpers: schema models, canonical JSON, Ed25519, JWK thumbprints, RFC 9421, id normalisation
├── engine/                   the scoring path, as a pure library: lanes, ledger, fusion, decision, runtime safety
├── service/                  the KYA service process: owns the in-memory state store; POST /score (engine) and POST /observe (after-session updaters)
├── jobs/                     write-time work outside the scoring path: injection scan, name lookup, bill fetch, memory and reputation updates, ₹1 test credit, hot list, optional slow lane
├── bank/                     mock bank: flows, rails, gateway, telemetry, probes, step-up, agent challenge
├── attacker_site/            outside attacker pages on a separate origin
├── actors/
│   ├── humans/               task cards, consent, session protocol
│   ├── bots/                 Selenium, Playwright, plain HTTP (naive + stealth)
│   ├── agents/               LLM agent runners: three page-reading modes, signing, challenge responder, mimicry 0–3
│   └── attacks/              attack library: sources × styles × goals
├── simulation/               synthetic principals and histories, agent registry, run orchestrator + label writer, population scenarios, fitted generator
├── data/                     generated only: raw/, labels/, splits/, state/, DATASET_CARD.md
├── training/                 fits actor models, novelty, goal models, fusion, calibration → models/
├── models/                   versioned trained artifacts + model cards
├── evaluation/               metrics, baselines, robustness studies, show pieces, latency → results/
├── console/                  analyst console for the live demo
└── tests/                    cross-area tests: contract validation, import boundaries, end-to-end golden sessions
```

### Who may import whom

| Area | May import | Must never import |
|---|---|---|
| `common/` | standard library + its listed deps | any other area |
| `engine/` | `common/` | `bank/`, `actors/`, `jobs/`, `simulation/`, `training/`, `evaluation/`, `console/`, `service/` |
| `service/` | `common/`, `engine/`, `jobs/` | everything else; nothing imports `service/` |
| `jobs/` | `common/` | `engine/` internals, `bank/`, `actors/` |
| `bank/` | `common/`; `jobs/` (write-time jobs such as the injection scan, run when the bank writes an event); reaches the service only over HTTP (`POST /score`, `POST /observe`) | `engine/` internals, `actors/` |
| `attacker_site/` | `common/`; reads `actors/attacks/` content | `engine/`, `bank/` |
| `actors/` | `common/`; reaches the bank only through a browser or HTTP | `engine/`, `bank/` |
| `simulation/` | `common/`; launches `actors/` as processes | `engine/` internals |
| `training/`, `evaluation/` | `common/`, `engine/` (features, scoring), `jobs/` (the same after-session updaters, so replays rebuild memory exactly as the live service does) | `bank/` |
| `evaluation/` (also) | `training/` (the dataset loader and the same time-ordered replay; one way: `training/` never imports `evaluation/`) | `bank/` |
| `console/` | `common/`; the service API and the audit log | `engine/` internals |

`tests/test_import_boundaries.py` enforces this table.

## 6. Invariants: never break these (tests enforce them)

1. **No LLM and no network calls in `engine/`.** The defender itself must not be prompt-injectable. LLMs are allowed only in `actors/agents/` and `jobs/slow_lane/`. The Prompt Guard classifier runs only in `jobs/injection_scan/`.
2. **Machine learning can only tighten.** No model output can relax an action that a rule requires.
3. **Missing evidence is never evidence of safety.** Absent fields count as unavailable and widen uncertainty.
4. **Fail safe.** Any error or timeout in a lane marks it degraded. The action becomes at least `step_up`, with the reason "Scoring degraded: <lane> unavailable". Allow is never the failure default.
5. **Reason codes on 100% of decisions,** at least 3 per decision, all from the catalogue.
6. **No leakage.** The scorer never reads labels. Calibration, thresholds and tuning use the validation split only. The test split is touched once, after the freeze. Volunteers are split by person. Memory replays from observed events in time order, never from labels.
7. **Actor-model features are behavioural.** Never use `agent_id`, `agent_mandate` or `agent_identity` as actor-model features. Identity belongs to the authenticity lane, and it would make detection look trivially easy (design risk p.30).
8. **Point-in-time state.** The scorer sees only state from before the session's timestamp.
9. **Reproducible.** Seeds are fixed. Every decision is logged with an input hash and the model, rule and catalogue versions, and replays to the same output.
10. **Synthetic data only.** No real names, accounts, phone numbers or UPI IDs. Keystrokes are stored as timing only, never key identity. The scorer never sees raw names, only the name-lookup result category.
11. **Fast.** Nothing loads per request, there are no network calls, and input is bounded. Target p95 ≤ 30 ms; the hard limit is 100 ms on a laptop CPU.
12. **Fairness.** The actor class alone never triggers a block. Probes change nothing a person can see or hear.

## 7. Commands

Fill these in as soon as they exist; agents rely on them.

All commands go through one cross-platform script, `kya.py`. Teammates use Windows, and Windows has no `make`.

```
setup:       python kya.py setup                 # makes .venv with Python 3.13; see docs/guides/RUN_AGENTS_LOCALLY.md
smoke test:  python kya.py smoke-test        # one bot + one run per agent mode on a throwaway bank; prints a table
agent job:   python -m actors.agents --job <run folder>/job.json   # what kya.py run calls for each agent run (2.4)
plan a batch: python kya.py plan --batch-seed B1 [--scale 0.1] [--only bots] [--machines m.json]
             # -> data/plans/plan_<laptop>.json; reads the attack cards, so only the lead runs it, never an AI session (2.1)
run a batch: python kya.py run --plan data/plans/plan_<laptop>.json [--only bots|agents] [--agent-model claude-haiku-5-5 --agent-share 0.5]   # needs KYA_HASH_SALT (and ANTHROPIC_API_KEY for Claude);
             # resumable; a fresh bank per run on the simulated clock; packs data/runs/<laptop>/outbox_<laptop>.zip
merge data:  python kya.py merge <outbox zips>   # checks every log and label, then writes data/raw, data/labels, data/runs.jsonl
bank:        python kya.py bank [--port 8000]    # record mode (allow all) unless KYA_SCORER_URL is set; checks agent signatures (1.9);
             # KYA_BANK_SEED=<file> starts it from a run's seed (contract 1.11.0) with its clock at the seed's moment
attacker site: python kya.py attacker-site [--port 8100]   # outside pages at http://localhost:8100; control token in KYA_SITE_CONTROL_TOKEN (1.10)
browser tests: KYA_BROWSER_TESTS=1 python kya.py test   # needs pip install -e .[dev,actors] and playwright install chromium
service:     python kya.py service [--port 8001]  # the scorer (POST /score); then start the bank with
             # KYA_SCORER_URL=http://127.0.0.1:8001 and payments are decided by KYA; state = the world as of 1 Nov (store: 2.6)
tests:       python kya.py test                  # extra pytest options go after: python kya.py test -k mandate
lint:        python kya.py lint                  # ruff check + format check
validate:    python kya.py validate <files> [--base | --mandate | --card | --label | --decision | --bank-seed]
golden:      python kya.py golden               # rebuild contracts/golden/ from simulation/golden/scenarios.py
mandate:     python kya.py mandate issue --principal C0101 --agent A0008 ... --out m.json   # signed by the customer's device key
             python kya.py mandate check m.json # well formed? signature genuine?
registry:    python kya.py registry list        # every agent: operator, declared framework, keys, registered/revoked
             python kya.py registry write       # rebuild data/state/agent_registry.json, the seed the bank loads (1.9); --out elsewhere
             python kya.py registry check r.json # would the bank accept this file?
attacks:     python kya.py attacks check        # the attack cards: ids, codes and counts only, never card text (2.5)
             python kya.py attacks lock | pages | author | report | seal | import   # the blind author's tools; see docs/decisions/attack-authorship.md. Never open sealed.zip
baseline:    python kya.py baseline <log files or folders>  # the frozen rule-based baseline's decision and the rules that fired (1.11)
paysim:      python kya.py paysim fetch | profile | report   # download PaySim (git-ignored), extract its shapes,
             # write docs/datasets/paysim.html (print it to the PDF beside it); 1.12
world:       python kya.py world write | check  # the 300 synthetic customers, their 6-month history and profiles
             # -> data/state/world/ (git-ignored, byte-identical on every laptop; hash pinned in test_world.py)
dataset:     python kya.py dataset build [--freeze] | check   # clean, split and check data/ -> data/splits/ (2.15);
             # prints counts and ids only; training runs `check` first
             python kya.py dataset generate   # the fitted generator: copies of train sessions -> data/generated/ (3.20); then `build`
             python kya.py dataset shortcuts  # one fact that gives the answer away? train + validation only -> data/splits/SHORTCUTS.json
             python kya.py dataset pack [--v2] # the dataset + labels as dist/kya-dataset-v1.zip (v2: v1 + batch B2 -> -v2.zip) for the submission (lead only: reads data/runs/)
human:       python kya.py human --person P-001 --card H02 [--lan-ip IP]   # one volunteer session (2.2):
             # sheet, a fresh bank, logs -> data/raw/, labels -> data/labels/; reads KYA_HASH_SALT from .env
train:       python kya.py train realism | actor-a | fusion   # the generator's realism check (AUC <= 0.60) -> results/realism/;
             # actor model A (2.8) -> models/actor_a/ (model, card), results/actor_a/metrics.json;
             # fusion (2.12): replays train + validation in time order -> models/fusion/, results/fusion/; never reads test
evaluate:    python kya.py eval [--split validation] [--bootstrap 1000] [--no-campaign]   # every table and figure (4.6-4.9)
             python kya.py eval freeze  # PLAN 4.5: FREEZE.json + git tag; only then: eval --split test (once)
latency:     python kya.py latency [logs] [--repeat 50]   # times the scorer step by step against p.21;
             # goldens + data/raw by default -> results/latency/latency.json (2.14)
reproduce:   python kya.py eval reproduce   # dataset check, retrain every model, compare hashes with FREEZE.json, rerun every metric
demo:        python kya.py demo up [--offset 300] [--keep]   # scorer :8001, banks :8000/:8010/:8020, console :8200
             python kya.py demo agent legit | hijack        # scene 2 / scene 3 (needs ANTHROPIC_API_KEY); ends the visit and prints its decision; rerun at will
             python kya.py demo replays                     # the 11 golden replays for the console (offline backup)
             python kya.py demo run stuffing|scraping|mule|signup|unsigned|no-mandate|stolen-mandate|forged-mandate|revoked-key
             python kya.py demo run card DOC-08 [--twin]    # after `demo up --cards DOC-08`; one fresh bank per run, scored live
console:     python kya.py console [--port 8200]            # the analyst console alone
```

## 8. Conventions and dependencies

- Python **3.13** on every machine (pinned in `pyproject.toml`, so results reproduce), with type hints, `ruff` and `pytest`. Unit tests live inside each area (`<area>/tests/`); cross-area tests live in `tests/`.
- Bank pages use server-rendered HTML with plain JS telemetry, so there's no front-end build step.
- These dependencies come from the design's reuse table (p.28–29); ask before adding anything else:
  - **Web and validation:** fastapi, uvicorn, pydantic, jinja2, httpx, jsonschema (checks logs against `contracts/`)
  - **Signatures:** pynacl or cryptography (Ed25519), and an RFC 9421 library or our own implementation (decided in PLAN 1.9)
  - **Rules:** cedar (Python bindings) or plain Python (decided in PLAN 2.9); hypothesis
  - **Models:** numpy, scikit-learn, lightgbm, interpret (EBM), mapie, ruptures
  - **Memory sketches:** datasketches (Apache DataSketches), datasketch (MinHash)
  - **Actors** (in `actors/` only): selenium, playwright, httpx, browser-use, ollama (Python client), mcp (Python SDK), and the Node packages `@playwright/mcp` and Midscene.js. All AI runs on local Ollama models at ₹0; no paid APIs (`docs/decisions/agents-bots-and-models.md`).
  - **Prompt Guard 2:** transformers + torch, in `jobs/injection_scan/` only
  - **Data and charts:** pandas, matplotlib, in `simulation/`, `training/` and `evaluation/` only
- Licences must be checked (PLAN 0.11) before any reuse ships.

## 9. Git and parallel work

- Use one branch per step, named `step-<id>-<short-name>`, and keep changes inside your area. Commit after each working piece.
- `contracts/` changes go in their own commit. Bump the version, add a CHANGELOG line, and update the examples and tests in the same commit. Only the lead merges contract changes.
- Never commit secrets. API keys go in `.env`, which is git-ignored; `.env.example` lists the names.

## 10. Never

- Never simplify or skip a design component without the lead's explicit decision.
- Never invent results, numbers or citations. If something isn't computed, write "not computed".
- Never weaken or delete a failing test to make it pass.
- Never refactor code outside the current step's area.
- Never put labels or ground truth inside event logs.
- Never touch the test split before PLAN step 4.5.
