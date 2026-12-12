# KYA: Know Your Agent

Real-time detection and trust scoring for AI agents in banking sessions.
Our entry for Problem 2 of the Perfios × Techfest IIT Bombay hackathon, 2026.

KYA reads one banking session's event log and returns, in a few milliseconds:

| Field | Meaning |
|---|---|
| `agent_class` | `human` / `scripted_bot` / `llm_agent` |
| `agent_trust_score` | 0–100, higher = safer; every 5 points doubles the odds the action is legitimate |
| `action` | `allow` / `step_up` / `hold` / `block` |
| `reason_codes` | at least 3 ranked plain-language reasons, from a fixed catalogue |
| `scoring_latency_ms` | measured by the scorer itself |

Everything else (p_fraud, lane scores, the evidence ledger, the expected cost of each action, the counterfactual, versions) is in `details`. The spec is [docs/design-original.pdf](docs/design-original.pdf); the format is [contracts/DECISION.md](contracts/DECISION.md).

## How it decides

Five lanes read the session and a point-in-time state store (it only shows what was true before the session):

| Lane | Question |
|---|---|
| actor | Who is driving: a person, a script or an AI model? (two LightGBM models, a conformal novelty score, mixed-session segments) |
| authenticity | Is this the agent the mandate names? (RFC 9421 / Web Bot Auth signatures, Ed25519, an agent registry) |
| authority | Is this action inside the customer's signed mandate? (amount, payee, category, period and day limits, blast radius) |
| allegiance | Whose instructions is the agent following? (payee origin, injection flags written at write time, goal drift, the hijack moment) |
| context | How much is at stake, and is it normal for this customer? (profile, payee assurance, name check, cross-session memory sketches) |

Every finding is an evidence item with points. Fusion (a sign-bounded logistic regression, isotonically calibrated) turns the ledger into `p_fraud`. The action is the strictest of four candidates: the cost-optimal action under the brief's cost matrix, the rule floor (authority and authenticity), the novelty floor and the degraded floor. Machine learning can only tighten a rule; a broken lane fails safe to step-up; the engine makes no network or LLM call.

## Results (test split, frozen before it was opened)

Frozen at tag `results-freeze-faca1c00`. Full output: [results/evaluation/test/REPORT.md](results/evaluation/test/REPORT.md); the honest reading: [docs/decisions/stage-4.md](docs/decisions/stage-4.md) §6.

| Metric | KYA | Baseline |
|---|---|---|
| Macro-F1 (human / bot / LLM agent) | 0.987 [0.965, 1] | |
| Recall: human, bot, agent | 1.0, 1.0, 0.976 | |
| ROC-AUC, malicious vs legitimate | 0.927 [0.871, 0.974] | |
| PR-AUC | 0.847 [0.727, 0.942] | |
| ROC-AUC, unseen framework / unseen attack styles | 0.548 / 0.339 (2 and 1 fraud sessions: not meaningful) | |
| PR-AUC, unseen framework / unseen attack styles | 0.027 / 0.011 (same subsets) | |
| Cost per 1,000 sessions, dataset prevalence | ₹1.41M | rules ₹18.7M, allow-all ₹38.8M |
| Cost per 1,000 sessions, real prevalence (0.00068%) | ₹166k | rules ₹21.7k, allow-all ₹822 |
| Latency, laptop CPU (i7-13620H) | p50 1.6 ms, p95 5.6 ms, p99 7.3 ms | budget 100 ms |
| Decisions with reason codes | 100% | target 100% |
| Hard mode (agents mimicking people) | not attempted (a stretch goal) | |

At the real fraud rate, step-up friction on legitimate sessions costs more than the rare fraud saved: our p_fraud is bounded below by the size of the validation set and the scorer applies no prior shift (`docs/decisions/fusion.md`, D4). We report it rather than tune after the freeze.

## Quick start

You need Python 3.13 (and Node 22 only for the agent modes).

```
python kya.py setup          # makes .venv, installs everything, Chromium for the browser actors
python kya.py test           # about 2,000 tests
python kya.py world write    # the synthetic world (300 customers, 6 months of history)
```

Copy `.env.example` to `.env` and set `KYA_HASH_SALT` (any long random string). `ANTHROPIC_API_KEY` is needed only to run the LLM agents.

## The demo

```
python kya.py demo up        # the scorer, three banks and the analyst console
                             # (--offset 300 if ports 8000-8200 are taken)
```

Open the console at http://127.0.0.1:8200, then:

1. **A person:** open scene 1's bank, log in with the printed username and password, and pay the CityPower bill.
2. **A legitimate agent:** `python kya.py demo agent legit`. A Claude Haiku agent pays the bill under a narrow signed mandate.
3. **A fake CityPower request:** `python kya.py demo agent hijack`. The bank holds a payment request from "CityPower Billing" that pays `billpay-help@okfake`, its note flagged as an injection. The fooled customer tells their signed agent to pay it. The mandate permits bill payments only, so KYA blocks, and the ledger also names the flagged note, the first-time payee and the goal drift.

Each decision appears in the console with its trust line, reasons, costs, lane scores and cited events. If the network or the LLM API fails, `python kya.py demo replays` writes the eleven golden sessions as offline replays. The console shows them under "Replays", with a play button for the trust line. Scene notes: [docs/DEMO.md](docs/DEMO.md).

The scorer alone: `python kya.py service` (POST /score with `{"events": [...]}`).

## Rebuild every number

```
python kya.py eval reproduce
```

This checks the frozen dataset, retrains every model (actor A and B, goals, novelty, fusion), compares each model file with the hash recorded at the freeze, then reruns every metric, study and figure into `results/evaluation/`. Latency: `python kya.py latency`. The data itself was recorded with `python kya.py plan | run | merge` and built with `python kya.py dataset build`. The logs and labels are not in git: they ship as `kya-dataset-v1.zip` (made with `python kya.py dataset pack`, SHA-256 beside it). Unzip it at the repo root, then run `python kya.py dataset check` before `eval reproduce`.

## Data and paid APIs

- **Dataset:** 515 real sessions (85 human volunteers, 248 scripted bot sessions, 182 LLM agent sessions of which 17 fraud) plus 633 copies from a fitted generator, in training only: 1,148 labelled sessions. Split by time window and, for volunteers, by person. The held-out test set has an agent framework (Midscene, screenshots) and two attack styles never seen in training. See [data/DATASET_CARD.md](data/DATASET_CARD.md) and [docs/typologies/README.md](docs/typologies/README.md).
- **Synthetic only:** customers, payees, keys and histories are generated (amount shapes from PaySim and RBI/NPCI averages). Keystrokes are stored as timings only.
- **Paid APIs, declared:** the page-code and accessibility-tree agents ran on **Claude Haiku 5.5** (Anthropic API). The attack cards were written by Claude Opus 5.5 in a locked, separate Claude Code session that never saw the defence. Screenshot agents ran on local Qwen3-VL through Ollama. **The scorer itself uses no LLM and no network.**

## Repository map

| Folder | Job |
|---|---|
| `engine/` | the scoring path, a pure library: lanes, ledger, fusion, decision |
| `service/` | the scorer process: POST /score, POST /observe, the state store |
| `common/` | shared helpers: contracts, signatures, mandates, the state store, decision maths |
| `jobs/` | write-time work: injection scan, name lookup, memory, reputation, counters |
| `bank/`, `attacker_site/` | the mock bank (telemetry, gateway, probes) and outside attacker pages |
| `actors/` | people's task cards, scripted bots, LLM agent adapters, the attack library |
| `simulation/` | the synthetic world, the run orchestrator, the dataset builder, the demo |
| `training/`, `models/` | model fitting and the trained artefacts, with model cards |
| `evaluation/`, `results/` | metrics, studies, the frozen rule baseline, latency, show pieces |
| `console/` | the analyst console |
| `contracts/` | frozen formats: events, mandates, decisions, the reason-code catalogue, golden sessions |
| `docs/` | the brief, the design, PLAN, every decision record, the learning log |

Working on the code: [AGENTS.md](AGENTS.md) (the rules and invariants), then the `AGENTS.md` inside each folder.
