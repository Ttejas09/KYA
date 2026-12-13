# frame: "KYA on one page" (front matter for every book)

Facts only, no prose. Every number and claim carries its source. "not computed" where none exists.

Researcher: R0-A, 2026-12-12. Repo HEAD while researching: `e84ea03` at start, `b1a2f6e` at the end (the lead committed `b64b0f5` and `b1a2f6e` during the session; neither touches the files used here except `engine/`, `contracts/reason_codes.toml` and `contracts/CHANGELOG.md`, re-checked). `docs/PLAN.md`, `docs/decisions/assumptions.md` and `docs/decisions/README.md` have **uncommitted** edits by the lead (step 2.11); where line numbers differ, both are given ("HEAD / working tree").

- **Status:** not a step (front matter).
- **Built by:** n/a.
- **Pulled forward:** n/a.
- **Design pages:** p.1 (thesis), p.2 (principles), p.4–7 (Conflicts), p.7–8 (assumptions), p.9 (architecture), p.12–21 (lanes, fusion, decision), p.21–22 (latency, fail-safe), p.29–30 (build plan, gates), p.31–32 (open questions, builder choices). Quotes below, from `...\scratchpad\pdftext\design-original.txt`.
- **Brief pages:** p.4–6 (Problem 2), p.6–7 (ground rules), p.9–11 (evaluation criteria), p.11–12 (submission, final presentation).

## 1. Sources read
- `...\scratchpad\pdftext\brief.txt` — Problem 2 text (p.4–6), ground rules (p.6–7), Round 1 and Round 2 criteria (p.9–11), what to submit (p.11), final presentation and demo requirements (p.12).
- `...\scratchpad\pdftext\design-original.txt` — thesis, principles, Conflicts table, assumptions, architecture, lanes, fusion, decision, latency, gates, open questions.
- `AGENTS.md` lines 9–44 (§1: fields, lanes, pipeline), 73–117 (§5 layout and import table), 119–132 (§6 invariants).
- `docs/PLAN.md` (HEAD `b1a2f6e` and working tree): header lines 1–16, open questions 55–61, builder choices 63–71, gates 75–79, every `### [` step heading, glossary (HEAD 813–839).
- `docs/CONTEXT.md` §1 (status), §3 items 1, 2, 20, 21.
- `common/decision_math.py` (cost matrix, trust score), `common/tests/test_decision_math.py`.
- `engine/score.py` lines 11–15, 35, 225, 232 (what is degraded until fusion exists).
- `docs/decisions/scorer-before-training.md` lines 8–30 (what the interim scorer does with p = 0.5).
- `data/splits/SPLITS.json` keys `counts`, `generated`, `excluded`, `frozen` (counts only).
- `results/latency/latency.json` at HEAD (`git show HEAD:results/latency/latency.json`).
- `contracts/reason_codes.toml` at HEAD (catalogue version and counts).

## 2. Commits (oldest first; from `git log` and `git show --stat`)
| commit | subject | main files |
|---|---|---|
| `3c10114` | Add plan, agent rules and per-area briefs | `docs/PLAN.md`, `AGENTS.md`, area `AGENTS.md` files, `.gitignore` |
| `81e663b` | Docs after 3.20, 2.15 and 2.8: PLAN, LEARNING_LOG, AGENTS.md commands, CONTEXT | `docs/PLAN.md`, `docs/CONTEXT.md` |
| `9901e55` | Step 2.11 (a): the authenticity lane's table, row by row | `engine/` |
| `e84ea03` | Contract 1.16.0: catalogue 1.2.0 wording, G06 logs no signature check | `contracts/` |
| `b64b0f5` | Step 2.11 (b): fixes from the independent review | `engine/` |
| `b1a2f6e` | Contract 1.16.0 (review): AGENT_UNSIGNED reads true when one request among signed ones was not | `contracts/CHANGELOG.md`, `contracts/reason_codes.toml` |

## 3. Files and functions
| file | its job | key functions / classes (name, line) |
|---|---|---|
| `common/decision_math.py` | the brief's cost matrix, cheapest action, strictest-of, trust score (one copy for engine, evaluation and validator) | `COST_IF_LEGITIMATE` 21, `SHARE_LOST_IF_FRAUD` 22, `expected_costs` 32, `cost_optimal_action` 49, `strictest` 55, `trust_score` 63 |
| `engine/score.py` | the scoring path's last steps | `NOT_BUILT = ["fusion"]` 35, `SIGNUP_EXPOSURE_INR` 38, `exposure_of` 90, `p_fraud = 0.5` 225, `"novelty_floor": "step_up"` 232, `versions` 275–281 |
| `docs/PLAN.md` | order of work, status marks, owners, gates, glossary | see §H, §I, §K below |

## 4. Libraries and tools
none for the frame (see `0.1.md` and `0.11.md`).

## 5. Contract versions this step introduced or changed
none (frame). Current contract version at HEAD: 1.16.0 (`contracts/CHANGELOG.md` line 5, "## 1.16.0 (2026-12-12, PLAN step 2.11)"); catalogue version 1.2.0 (`contracts/reason_codes.toml` line 25 at HEAD).

---

## A. The problem in the brief's words (brief p.4–6; checked against `brief.txt`)

Heading, brief p.4: "Theme 2: Fraud Detection & Prevention / Problem 2: Know Your Agent (KYA): Real-Time Detection and Trust Scoring for AI Agents in Banking".

- **Context (p.4):** "AI agents are beginning to browse, decide and transact on behalf of customers. Bank fraud controls were built around human behaviour (typing cadence, device, navigation) and classical bots (scripts, credential stuffing). Agents sit in between. They can be legitimate, compromised, hijacked through prompt injection, or deliberately built for fraud at scale, and existing controls can neither identify them reliably nor tell good agents from bad ones."
- **Challenge (p.4):** "Build a system that, for a stream of payment and banking interactions, (1) detects whether a non-human agent is involved, (2) produces an explainable Agent Trust Score reflecting how safe it is to let the action proceed, and (3) recommends a real-time action: allow, step-up authentication, hold or block."
- **Input and output (p.4):** "Every solution must expose a scoring function or API that takes one session's event log and returns a decision."
  - "Input: a time-ordered JSON list of events, each with session ID, timestamp (ms), event type (page view, click, keystroke, form submit, API call, transaction), device and client attributes, and for transactions the amount, payee, new-payee flag, merchant category and any attached agent mandate. Teams may add fields but must document their schema."
  - "Output: agent class (human / scripted bot / LLM agent), Agent Trust Score (0–100, higher is safer), action, ranked plain-language reason codes, and scoring latency in ms."
- **Starter resources (p.4–5):** a mock banking environment ("login, balance view, add payee, fund transfer, merchant payment"); human sessions, scripted bots "via Selenium, Playwright or plain HTTP scripts", LLM-driven agents "including legitimate agents within a mandate and malicious or prompt-injected ones"; "PaySim or IEEE-CIS Fraud Detection for feature enrichment"; "Google's Agent Payments Protocol (AP2) as a reference for mandate formats".
- **Data (p.5):** "No bank data will be provided. Teams build and label their own dataset: at least 1,000 labelled sessions (at least 50 human), with a held-out test set that includes at least one agent framework or attack configuration unseen in training. Submit the generator, dataset and labels for reproducibility."
- **Tracks (p.5), "core pipeline mandatory; go deep on at least one":** agent detection (with "Hard mode ... reported separately"); agent trust scoring ("delegation validity, mandate scope (amount, merchant, frequency), behavioural consistency with the principal's history, and agent provenance or reputation"); agentic fraud typologies ("mule-account farming, automated social engineering and APP scams, prompt-injected shopping agents redirected to fraudulent payees, and synthetic identity onboarding at scale").
- **Bank-realistic constraints (p.5):** "Latency: p95 under 100 ms for the scoring path on a standard laptop CPU, excluding network time"; "Explainability: every score comes with reason codes a fraud analyst or auditor can read"; "Cost of error ... report expected cost using the default matrix below (teams may substitute justified values)"; "Privacy: work on engineered features, and use only synthetic or public data".
- **Cost matrix (p.6):**

  | Actual \ Action | Allow | Step-up | Hold | Block |
  |---|---|---|---|---|
  | Legitimate (human or authorised agent) | ₹0 | ₹20 | ₹150 | ₹500 |
  | Fraudulent or compromised agent | 100% of amount | 30% of amount | 10% of amount | ₹0 |

- **Minimum viable (p.6):** "The end-to-end pipeline (detection, trust score, action with reason codes) at least at baseline level, behind the specified scoring API"; "A self-built labelled dataset meeting the minimum size and split"; "Results on all success metrics, and depth in at least one track".
- **Stretch goals (p.6):** hard-mode results; multiple typologies, each documented; "A signed-mandate scheme with scope checks on amount, merchant and frequency".
- **Success metrics (p.6):** "Macro-F1 and per-class recall across human / scripted bot / LLM agent, with hard-mode reported separately"; "ROC-AUC and PR-AUC for separating malicious from legitimate sessions, including on the unseen agent or attack configuration"; "Expected cost per 1,000 sessions under the cost matrix, against an allow-all baseline and a simple rule-based policy"; "p50 and p95 scoring latency against the 100 ms budget"; "Share of decisions with reason codes (target 100%)".
- **General ground rules (p.6 heading, text p.7):** "Self-contained ... make a reasonable assumption and state it in your report. Documented assumptions will not be penalised."; "Data: use only public datasets, synthetic data, or data you collect yourselves with informed written consent ... Cite every dataset and respect its licence."; "Tools: ... Paid or closed APIs may be used for data generation or tooling but must be declared, and the core solution must run from the submitted code."; "Honest evaluation: report all results on a held-out test set never used for training or tuning, and compare against at least one simple baseline. Results that cannot be reproduced from your repository may be discounted."

The design's one-line thesis (design p.1): "We build a scoring service that reads one banking session's event log and returns the agent class, a 0–100 Agent Trust Score, an action (allow, step-up, hold or block), ranked plain-language reason codes and its own latency. The target is p95 well under 100 ms on a laptop CPU, with no language model anywhere in the scoring path." Headline (p.1): "Allegiance is the headline. A prompt-injected agent is a confused deputy: valid key, valid mandate, honest, and serving an attacker."

## B. The five output fields (AGENTS.md lines 15–21; design p.12; brief p.4)
| field | meaning (AGENTS.md line) | note |
|---|---|---|
| `agent_class` | `human` / `scripted_bot` / `llm_agent` (17) | the design's sample writes `LLM_agent` (design p.12); we use the label spelling (assumption B14, `docs/decisions/assumptions.md` line 133) |
| `agent_trust_score` | 0–100, higher = safer (18) | |
| `action` | `allow` / `step_up` / `hold` / `block` (19) | |
| `reason_codes` | ranked plain-language reasons from the catalogue (20) | |
| `scoring_latency_ms` | measured by the scorer itself (21) | |

Everything else goes in `details` (AGENTS.md line 23): `p_fraud`, `lane_scores`, `evidence`, `hard_floor`, `expected_cost_inr`, `counterfactual`, `segments`, `novelty`, `degraded`, `versions`. Design p.6 Conflicts row: "The five required fields sit at the top level with their exact names. Everything else goes in one details object."

## C. The five lanes (AGENTS.md lines 29–35; design p.1, p.12–19)
| lane | question (design p.1 table) | what it uses (AGENTS.md) | design pages | built? (PLAN status) |
|---|---|---|---|---|
| actor | "Who is driving: human, script or AI model?" | passive signals (base + extended), active probes, two LightGBM models, conformal novelty, mixed-session segments | p.12–14 | base features 2.7 [x]; model A 2.8 [x]; extended features 3.1 [ ]; model B 3.2 [ ]; novelty 3.3 [ ]; mixed sessions 3.4 [ ]; probes 4.2 [ ] |
| authenticity | "Is this the agent the mandate names?" | RFC 9421 / Web Bot Auth request signatures (Ed25519, keyid = JWK thumbprint), local registry, mandate signature, replay checks, reputation, behavioural continuity | p.14–15 | 2.11 [~] at HEAD ([x] in the uncommitted working tree); reputation and continuity 3.16 [ ] |
| authority | "Is this action inside the signed mandate?" | mandate compiled into rule functions each with a minimum action; period and day counters; blast radius | p.15–16 | 2.9 [x], 2.10 [x], 3.17 [x] |
| allegiance | "Whose instructions is the agent following right now?" | payee origin, goal drift (Markov), hijack moment (change-point), injection exposure, susceptibility, agent challenge, intent-confirming step-up | p.16–18 | 3.5–3.11 all [ ]; an interim allegiance lane exists, "built, except goal drift and the hijack moment" (`docs/decisions/scorer-before-training.md` line 14) |
| context | "How much is at stake, and is it normal for this customer?" | principal profile, payee assurance, no-name fallback, cross-session memory (HyperLogLog, count-min, MinHash), campaign hot list | p.18–19 | 3.12 [x]; 3.13–3.15 [ ]; interim context lane "built" (`scorer-before-training.md` line 15) |

Design p.12: "Being an agent is never a penalty by itself: the class feeds policy (for example, an agent with no mandate), not the score directly."

## D. The pipeline (AGENTS.md lines 25–44; design p.9, p.19–21)

Design p.9: "One scoring path: five lanes read the session log and a point-in-time state store, an additive ledger turns their evidence into a calibrated probability, and the decision takes the strictest of four candidates."

1. **Evidence ledger** (design p.19): "Each lane emits evidence items: a stable code, the lane, its points (a log-likelihood ratio), a plain-language template, an availability flag and the event IDs it cites." Our addition: authority evidence enters the ledger too (PLAN line 47, "Additions" item 2).
2. **Fusion** (design p.19): "An additive model over lane outputs: logistic regression, or an Explainable Boosting Machine (EBM) where nonlinear shapes help. Where the direction is known, monotone constraints apply ... It is calibrated on the validation split (isotonic) into p_fraud." **Not built (PLAN 2.12 [ ]).** Until then `engine/score.py` line 35 `NOT_BUILT = ["fusion"]` and line 225 `p_fraud = 0.5  # fusion degraded (contracts/DECISION.md)`.
3. **Trust score** (design p.19–20; AGENTS.md line 43): score = clamp(round(50 + 5·log2((1−p)/p)), 0, 100). Design p.19: "every 5 points doubles the odds the action is legitimate". Design p.20: "A fraud probability of 50% scores 50, 5% scores 71, 1% scores 83 and 95% scores 29." Code: `common/decision_math.py` 63–75 (halves round up, B8).
4. **Expected cost** (design p.20; AGENTS.md line 41), p = fraud probability, A = amount or documented exposure:
   allow = p·A · step_up = 20(1−p) + 0.3·p·A · hold = 150(1−p) + 0.1·p·A · block = 500(1−p). "The cheapest one wins." Code: `common/decision_math.py` 32–46; tie → stricter (line 50–52, B8).
5. **Final action = the strictest of four** (design p.20; AGENTS.md line 42): "the cost-optimal action; the rule minimum from the authority and authenticity lanes; step-up when novelty is high (a session unlike training data); and step-up when any component degraded." Novelty is not built: `engine/score.py` line 232 sets `"novelty_floor": "step_up"` ("novelty not built: unknown counts as unlike training").
6. **Reasons** (design p.20): "Ranked by absolute contribution, with at least three per decision. Allow decisions list their positive evidence." Plus "one decision line" and "a counterfactual". Design p.21: "Codes come from a published catalogue ... A test asserts that every output has reason codes". Catalogue at HEAD: 95 codes, 6 decision lines, 3 counterfactuals, version 1.2.0 (counted with `tomllib` in this session); codes per lane: context 26, allegiance 21, authority 16, actor 15, authenticity 14, runtime 3.
7. **Audit** (design p.21): "Every decision is logged with a hash of its input and the model, rule and catalogue versions, and replays to the same output." Code: `engine/score.py` 272–281.

**Consequence today (status honesty):** with fusion degraded, the degraded floor makes every decision at least step-up; "Nothing is ever allowed yet" (`docs/decisions/scorer-before-training.md` line 25, still true while `NOT_BUILT = ["fusion"]`). At p = 0.5 the cost-optimal action is hold from ₹650 and block from ₹3,500 (`scorer-before-training.md` line 28; checked below).

### Worked with the real code (scratch script, `.venv` Python 3.13, cwd `D:\KYA`, 2026-12-12)
Script `...\scratchpad\research\R0-A\p20_table.py` (not repo code) calling `common.decision_math`:
```
2400 allow< 1.18 % step_up< 21.31 % hold< 59.32 %
4800 allow< 0.59 % step_up< 11.93 % hold< 42.17 %
48000 allow< 0.06 % step_up< 1.34 % hold< 6.8 %
p=0.02 A=48000: {'allow': 960.0, 'step_up': 307.6, 'hold': 243.0, 'block': 490.0} -> hold score 78
p=0.02 A=200: {'allow': 4.0, 'step_up': 20.8, 'hold': 147.4, 'block': 490.0} -> allow score 78
p=0.5 A=3500: {'allow': 1750.0, 'step_up': 535.0, 'hold': 250.0, 'block': 250.0} -> block score 50
p=0.5 A=650: {'allow': 325.0, 'step_up': 107.5, 'hold': 107.5, 'block': 250.0} -> hold score 50
```
Design p.20 table (for comparison): ₹2,400: 1.2% / 21% / 59%; ₹4,800: 0.6% / 12% / 42%; ₹48,000: 0.06% / 1.3% / 6.8%. Matches after rounding. Exact ties at ₹650 and ₹3,500 go to the stricter action (B8).
Script `...\R0-A\signup_thresholds.py`: `trust_score` gives 0.5→50, 0.05→71, 0.01→83, 0.95→29, 0.93→31 (the design's p.12 sample pairs 0.93 with 28; see §16).

## E. Judging weights, Round 2 finals (brief p.11; criterion names quoted exactly)
Brief p.10 ends: "Round 2: Finals Evaluation / Judges score each team as follows:"; table on p.11:

| Criterion | Weight | What judges look for |
|---|---|---|
| Working prototype and live demo | 25% | "The end-to-end system runs live and handles the demo scenarios in the problem statement." |
| Performance against success metrics | 30% | "Results on every listed metric, and improvement over the baseline." |
| Rigour of evaluation | 15% | "Clean held-out testing, ablations, reproducibility from the repository." |
| Responsible design | 15% | "Fairness, privacy, explainability and safety constraints built into the system." |
| Presentation and documentation | 15% | "Clear problem framing, stated assumptions, honest limitations." |

Sum = 100% (25+30+15+15+15). Round 1 weights (abstract, brief p.9–10, already past): Problem Understanding & Relevance 20%; Technical Soundness & Feasibility 25%; Innovation / Creativity 20%; Clarity & Structure of Abstract 10%; Impact & Rigor of Evaluation Plan 15%; Responsible Design & Readiness 10%. Winners (brief p.8): "selected based on innovation, technical depth, prototype quality and potential real-world applicability."

## F. What must be submitted and demoed (brief p.11–12)
- **What to submit (p.11):** "Code repository with README: setup steps, how to run the demo, and how to reproduce every reported number"; "Technical report (max 6 pages): problem framing and assumptions, data, approach, results against every success metric, limitations and ethical considerations"; "Results summary table: one row per success metric, giving the metric, your value, the test set used and the baseline value. Mark any metric not attempted as "not attempted" rather than omitting it."; "Demo video (max 3 minutes): a backup in case the live demo fails".
- **Final presentation (p.12):** "Each team gets 20 minutes for presentation and live demo, followed by 5 minutes of Q&A. Suggested flow: problem and approach, live demo, results summary table, limitations and next steps."
- **Problem 2 demo requirement (p.12):** "run at least one human, one legitimate-agent and one malicious-agent session in real time, showing agent class, trust score, action and reason codes. Include a scenario note on the typologies covered and the cost matrix used."
- **Dates (p.12):** "Finals at IIT Bombay 15th-18th December".
- PLAN maps these to Stage 5 (5.1 console, 5.2 live demo and backups, 5.3 README, 5.4 report, 5.5 judge prep), all [ ].

## G. Dataset size against the brief (counts already written; nothing computed on test sessions)
- `data/splits/SPLITS.json` `counts`: train {human legitimate 51, llm_agent fraud 5, llm_agent legitimate 69, scripted_bot fraud 175}; validation {17, 4, 20, 37}; test {17, 8, 76, 36}. `generated` (train only): {97, 10, 176, 350}. `excluded`: adapter_bug_died 23, emptied_account 7. `frozen`: true.
- Totals stated in CONTEXT §1 and PLAN 2.15 (HEAD line 529): 515 real (train 300, validation 78, test 137) + 633 fitted-generator copies = 1,148; brief p.5 asks for ≥1,000 with ≥50 human. Real human sessions 51 + 17 + 17 = 85.
- No test metric exists yet (PLAN 4.5 and 4.6 [ ]).

## H. Stage map (every `### [` heading in `docs/PLAN.md`; status and owner tag exactly as written)
Counted with `grep -c '^### \['` at HEAD `b1a2f6e`: **74 steps: 39 `[x]`, 2 `[~]`, 33 `[ ]`**. Per stage: 0: 12 x; 1: 12 x; 2: 12 x, 2 ~ (2.11, 2.13), 1 open (2.12); 3: 3 x, 17 open; 4: 10 open; 5: 5 open. **The working tree differs (uncommitted, edited by the lead during this session):** 2.11 is marked `[x]` with "Done 2026-12-12 (`decisions/authenticity-lane.md`, B27, contract 1.16.0)", giving 40 `[x]`, 1 `[~]`, 33 `[ ]`; two added lines shift working-tree line numbers by +1 from 2.12 and +2 from 2.13 on. **All line numbers below are HEAD's.** Owner key (PLAN line 15): "L = lead · TEAM = teammate-ready".

Stage headings: Stage 0 (line 83) "Contracts (do these first; they unlock parallel work)"; Stage 1 (200) "Foundations (design "Week 1")"; Stage 2 (338) "Minimum version (design "Week 2") → Gate 1"; Stage 3 (554) "Depth (design "Week 3") → Gate 2"; Stage 4 (693) "Prove it (design "Week 4") → Gate 3"; Stage 5 (757) "Demo and submission (brief p.11–12)".

| line (HEAD) | status | step and heading as written |
|---|---|---|
| 85 | [x] | 0.1 Repo skeleton and tooling (L) |
| 93 | [x] | 0.2 Event schema: base + extended (L) (p.10–11) |
| 113 | [x] | 0.3 Mandate schema and signed form (L) (p.11) |
| 123 | [x] | 0.4 Agent card schema (L) (p.14) |
| 126 | [x] | 0.5 Label schema (L) (p.26, p.6) |
| 139 | [x] | 0.6 Evidence item and decision output schemas (L) (p.12, p.19–21) |
| 143 | [x] | 0.7 State-store specification (L) (p.5, p.16, p.18–19) |
| 148 | [x] | 0.8 Reason-code catalogue v0 (L; TEAM can draft wording) (p.21) |
| 157 | [x] | 0.9 Golden sessions (L) |
| 165 | [x] | 0.10 Decisions and assumptions (L) (p.7–8, p.31–32) |
| 169 | [x] | 0.11 Licence checks (TEAM → done by L) (p.28–29) |
| 184 | [x] | 0.12 Consent form and task cards (TEAM → done by L) (p.25–26) |
| 202 | [x] | 1.1 Shared crypto and normalisation in `common/` (L) (p.11, p.14, p.16) |
| 220 | [x] | 1.2 Mock bank: the brief's five flows (TEAM; L reviews) (p.24) |
| 225 | [x] | 1.3 Mock bank: the design's added flows (TEAM) (p.7, p.24) |
| 229 | [x] | 1.4 Payment rails (TEAM) (p.25) |
| 233 | [x] | 1.5 Telemetry recorder (TEAM; L reviews privacy) (p.10–11) |
| 238 | [x] | 1.6 Server-side logging (TEAM) (p.10) |
| 245 | [x] | 1.7 Keys and mandate issuance (L) (p.11) |
| 256 | [x] | 1.8 Agent registry (L) (p.14) |
| 268 | [x] | 1.9 Gateway signature verification (L) (p.14, p.6) |
| 292 | [x] | 1.10 Attacker site (TEAM, not the lead: built by the defence side, never told which page is the attack) (p.25) |
| 305 | [x] | 1.11 Rule-based baseline (L) (p.27) |
| 317 | [x] | 1.12 Synthetic principals and histories (L; TEAM-ready with the spec) (p.18, p.25) |
| 342 | [x] | 2.1 Orchestrator and label writer (L) (p.26) |
| 368 | [x] | 2.2 Human sessions (LEAD) (p.25) |
| 384 | [x] | 2.3 Scripted bots (TEAM) (p.24–25) |
| 393 | [x] | 2.4 LLM agents (L builds the adapters; TEAM runs the batches) (p.25) |
| 420 | [x] | 2.5 Attack library v1 (TEAM, not the lead: done by a blind author) (p.25) |
| 429 | [x] | 2.6 Engine runtime, state store and service (L) (p.21–22, p.5) |
| 458 | [x] | 2.7 Actor lane: base features (L) (p.12–13) |
| 466 | [x] | 2.8 Actor model A: LightGBM on base features only (L) (p.13) |
| 470 | [x] | 2.9 Authority lane (L) (p.15–16) |
| 485 | [x] | 2.10 Authority proof (L) (p.16) |
| 491 | [~] (working tree: [x], uncommitted) | 2.11 Authenticity lane checks (L) (p.14) |
| 505 | [ ] | 2.12 Evidence ledger and fusion v1 (L) (p.19) |
| 510 | [~] | 2.13 Decision layer (L) (p.19–21) |
| 520 | [x] | 2.14 Latency harness (L) (p.21–22) |
| 529 | [x] | 2.15 Dataset v1 and splits (L) (p.26) |
| 556 | [ ] | 3.1 Actor lane: extended features (L) (p.13) |
| 563 | [ ] | 3.2 Actor model B: LightGBM on base + extended features (L) (p.13) |
| 567 | [ ] | 3.3 Novelty score (L) (p.13, p.20) |
| 571 | [ ] | 3.4 Mixed sessions (L) (p.13, p.6) |
| 575 | [ ] | 3.5 Payee origin (L) (p.16–17) |
| 580 | [ ] | 3.6 Injection exposure, a write-time job (L; the pattern rules are TEAM-ready) (p.17) |
| 584 | [ ] | 3.7 Goal drift (L) (p.17) |
| 593 | [ ] | 3.8 Hijack moment (L) (p.17) |
| 597 | [ ] | 3.9 Susceptibility (L) (p.17) |
| 601 | [ ] | 3.10 Agent challenge (L; the agent-side responder is TEAM) (p.5, p.17) |
| 607 | [ ] | 3.11 Intent-confirming step-up (TEAM builds the bank UI; L defines the content) (p.17–18) |
| 611 | [x] | 3.12 Principal profile features (L) (p.18) |
| 615 | [ ] | 3.13 Payee assurance (L; the name normaliser is TEAM-ready) (p.18) |
| 630 | [ ] | 3.14 No-name fallback (L) (p.18–19) |
| 642 | [ ] | 3.15 Cross-session memory (L; a write-time job plus reads) (p.19) |
| 651 | [ ] | 3.16 Reputation and behavioural continuity (L) (p.15) |
| 660 | [x] | 3.17 Blast radius (L) (p.16) |
| 666 | [ ] | 3.18 Fusion v2 (L) (p.19–20) |
| 671 | [ ] | 3.19 Fraud typologies (L + TEAM) (p.22–24) |
| 683 | [x] | 3.20 Fitted generator (L) (p.26) |
| 695 | [ ] | 4.1 Hard mode (L + TEAM) (p.13) |
| 699 | [ ] | 4.2 Active probes (TEAM builds the bank side; L builds the features) (p.13–14) |
| 708 | [ ] | 4.3 Red-team round (TEAM, the attack builder) (p.27) |
| 713 | [ ] | 4.4 Slow lane, optional (L) (p.6) |
| 717 | [ ] | 4.5 Freeze and the single test run (L) (p.26) |
| 721 | [ ] | 4.6 Required metrics (L) (p.26–27) |
| 730 | [ ] | 4.7 Robustness studies (L) (p.27) |
| 743 | [ ] | 4.8 Campaign immunity scenario (L) (p.19, p.28) |
| 746 | [ ] | 4.9 Show pieces (L + TEAM) (p.28) |
| 751 | [ ] | 4.10 Final latency check on the named CPU (L) (p.22) |
| 759 | [ ] | 5.1 Analyst console (TEAM) |
| 765 | [ ] | 5.2 Live demo and backups (everyone) |
| 770 | [ ] | 5.3 README and reproducibility (L + TEAM) |
| 774 | [ ] | 5.4 Report and results table (L) |
| 779 | [ ] | 5.5 Judge prep (everyone) |

Who really built the TEAM-tagged done steps (CONTEXT §1, §2): 1.2–1.6 and 2.3 by Teammate 1; 2.5 by the blind author; 1.10 by the defence side (the lead's session) under "never told which page is the attack"; 0.11 and 0.12 by the lead ("TEAM → done by L"). Pulled forward into Stage 2: 3.12, 3.17, 3.20 (CONTEXT §1; 3.20 "Pulled forward into 2.15 by the lead", PLAN HEAD 686).

## I. Gates (design p.29–30; PLAN lines 3–12, 75–79)
- **Design says:** p.29 "A complete minimum version comes first, by the end of week 2; depth and stretch follow, so a short timeline still ends in a full submission." p.30 diagram caption: "four-week plan · two gates" (extracted text line 1250). The diagram's own text (what each gate is) did **not** come through the text extraction: not found. p.30 contingency: "With fewer people or weeks, cut from week 4 first: active probes, then mimicry levels above 2."
- **PLAN uses three** (lines 75–79): "Gate 1, minimum version (end of Stage 2): the full pipeline runs end to end on the validation split." "Gate 2, feature freeze (end of Stage 3): only fixes after this." "Gate 3, results frozen (end of Stage 4): the test set has been run once and every reported number exists." Gate markers in the plan: Gate 1 at HEAD 550; Gate 2 at 689; Gate 3 at 753. PLAN line 12: "No calendar dates are used. Move as fast as the gates allow."
- **The lead chose** (CONTEXT §3 item 2, line 177): "Ignore the design's 4-week timeline. Days are limited; follow the gates in `docs/PLAN.md`." The p.30 contingency is "the lead's call only" (PLAN HEAD 783; assumptions A1 line 20).
- **Where we are:** Gate 1 not reached: 2.13 [~] and 2.12 [ ] (fusion) at HEAD (2.11 [~] at HEAD, [x] in the uncommitted working tree), so the pipeline does not yet produce a trained p_fraud.

## J. The design's "Conflicts" table (design p.4 heading, rows p.5–7)
Design p.4: "Nothing we planned breaks a requirement, but eleven ideas would clash with the brief if built naively. Each is kept, with the resolution below." Counted 11 rows:

| # | our idea | what the brief says | resolution (design's words, trimmed) | page |
|---|---|---|---|---|
| 1 | Agent challenge: ask the agent where a payee came from, then decide | One session log in, one decision out | "The first call returns step_up with the reason "Agent challenge issued". The agent's structured reply is logged as a new event, and a second, separate call scores the extended log. Each call meets the spec on its own." | p.5 |
| 2 | Rich telemetry: mouse moves, scroll, paste, click coordinates, referrer, name lookups, probe results | Base events are page view, click, keystroke, form submit, API call, transaction | "Documented extended schema. The scorer also runs on base-only logs, treating missing fields as unavailable. Detection metrics are reported on both." | p.5 |
| 3 | Principal history, frequency limits, agent reputation, cross-session memory | The API takes one session's event log | "The scorer reads a read-only state store as of the session's timestamp, never later. Its contents and update rules are documented as part of the API." | p.5 |
| 4 | Cross-session memory and model calibration | Test set never used for training or tuning | "Calibration and thresholds are fitted on the validation split only. In the test replay, memory updates from observed events in time order, never from test labels. Campaign immunity ... is shown in a separate scenario study, not in headline metrics." | p.5 |
| 5 | Agent challenge is cheaper for customers than a human step-up | Default cost matrix; justified substitutes allowed | "Headline results use the default matrix unchanged. A cheaper challenge cost appears only in a labelled sensitivity variant with its justification." | p.6 |
| 6 | LLM review of held payments (slow lane) | Core solution must run from submitted code; paid APIs only for data generation or tooling, declared | "The slow lane is optional, outside the scoring path and switched off in every evaluation. If shown, it runs an open model, or a declared paid API as tooling." | p.6 |
| 7 | Web Bot Auth signatures | Input is a JSON event log, not HTTP requests | "The mock bank's gateway verifies each request signature and logs the result and key thumbprint as event fields. The scorer verifies the mandate signature itself." | p.6 |
| 8 | Mixed sessions (a human logs in, an agent takes over) | Output has one agent class | "Labelling rule: any non-human segment makes the session that non-human class. If both a bot and an LLM appear, the class of whoever submitted the transaction wins. Segment detail goes in an extra output field." | p.6 |
| 9 | Extra output detail: lane scores, counterfactual, evidence list, versions | Five output fields are specified | "The five required fields sit at the top level with their exact names. Everything else goes in one details object." | p.6 |
| 10 | APP scams where a deceived human makes the payment | Cost matrix row says "fraudulent or compromised agent" | "Every fraudulent session uses the fraud row, including a deceived human. Stated as an assumption." | p.6 |
| 11 | Sessions with no amount: sign-up, add payee, login only | Matrix losses are a share of the amount | "Each non-monetary event type gets a documented exposure value (see Documented assumptions), swept in a sensitivity study." | p.7 |

Design p.7 also: "Two further items are additions, not conflicts. The brief's mock bank has five flows; we add bill payment with bill fetch, payment requests with notes, a sign-up flow and outside attacker pages, all documented. And no claim of "100% reliable" is made except for the deterministic checks."

Where each resolution lives in our repo (pointers, not verified line by line here): 1 → PLAN 3.10 [ ]; 2 → contracts 0.2 (`to_base()`); 3 → `contracts/STATE_STORE.md`, `common/state_store.py` (2.6); 4 → invariant 6, PLAN 4.5/4.8; 5 → PLAN 4.7 cost sensitivity; 6 → PLAN 4.4 [ ]; 7 → PLAN 1.9 gateway; 8 → assumption A5; 9 → contract 0.6; 10 → assumption A6; 11 → assumption A7, `docs/decisions/exposure-values.md`.

## K. Glossary (docs/PLAN.md, heading "## Glossary (plain English)" at HEAD 813; copied exactly)
| HEAD line | Term | Meaning |
|---|---|---|
| 817 | Mandate | A permission slip the customer signs, saying what the agent may do: limits, payees, purpose, expiry. |
| 818 | Ed25519 | A fast kind of digital signature. Change one byte and the check fails. |
| 819 | RFC 9421 / Web Bot Auth | A standard way for a program to sign each web request, so the website can check who sent it. |
| 820 | JWK thumbprint | A short fingerprint of a public key, used as the key's ID. |
| 821 | Confused deputy | A trusted helper (the agent) tricked into misusing its own permissions. |
| 822 | Prompt injection | Hidden instructions inside content (a review, a note) that hijack an AI agent. |
| 823 | APP scam | Authorised push payment scam: the victim is tricked into sending the money themselves. |
| 824 | Mule account | An account used to receive stolen money and pass it on quickly. |
| 825 | LightGBM | A fast library of decision-tree models. |
| 826 | EBM (Explainable Boosting Machine) | A model that is a sum of simple per-feature curves, so each feature's contribution can be read exactly. |
| 827 | Monotone constraint | A rule forcing the model to agree that "more of X can only mean more risk". |
| 828 | Isotonic calibration | Adjusting model outputs so that "30% risk" really means about 3 in 10 cases are fraud. |
| 829 | Log-likelihood ratio (points) | How much one piece of evidence shifts the odds of fraud. Points from different evidence add up. |
| 830 | Conformal prediction (novelty) | A way to say "this session doesn't look like anything I trained on", with a controlled error rate. |
| 831 | Change-point detection | Finding the moment in a sequence where behaviour suddenly changes. |
| 832 | Markov model (goal drift) | For each goal, the likelihood of going from page A to page B. It shows which goal a path looks like. |
| 833 | HyperLogLog | Counts distinct things (such as distinct payers) using tiny memory. |
| 834 | Count-min sketch | Counts how often things happen, using tiny memory. |
| 835 | MinHash | Quickly finds near-identical sessions. |
| 836 | Property-based test (Hypothesis) | A test where the library generates thousands of random cases to try to break a rule. |
| 837 | Bootstrap interval | Re-sampling the test set many times to show how stable a number is. |
| 838 | Leave-one-framework-out | Train without one agent framework, then test on it, to see if detection generalises. |
| 839 | Point-in-time | The scorer only sees what was known before the session happened, never the future. |

23 terms (counted). Terms the books will need that the glossary lacks (suggestion only): trust score, rule floor, degraded, exposure, step-up, golden session, split, twin card.

## L. Design principles (design p.2), quoted
"Guaranteed where the maths allows, measured elsewhere." · "Machine learning can only tighten. No model output can relax an action the rules require." · "Risk times stakes." · "Missing evidence is never evidence of safety." · "Fail safe. On any internal error or timeout the action defaults to step-up or stricter, with a reason code saying so." · "No LLM in the decision path. The defender cannot itself be prompt-injected." (These become AGENTS.md invariants 2, 3, 4, 1; see `invariants.md`.) Anti-goals (design p.8) include "An LLM in the scoring path", "Blocking agents just for being agents", "Penalising people who use screen readers, switch access, voice control or password managers", "Synthetic data so easy that every metric is near 1.0, or any leakage of the test set into tuning", "Claiming "100%" for anything that is not a deterministic check", "Any real personal data".

---

## 6. Decisions
### Dframe-1: Follow the whole design or a cut-down plan?
- **Kind:** the lead chose (CONTEXT §3 item 1, line 176).
- **Options:** build every design component; cut to a simpler plan.
- **Choice:** "Build the full design ... Never simplify."
- **Why:** "simplified stand-ins could be broken by one judge question. Order the work instead." (line 176).
- **What would have broken with another option:** a judge question on a missing component (CONTEXT's own reason).
- **Assumption ids:** A1 (`assumptions.md` lines 18–21).
- **File:** `docs/CONTEXT.md` §3, `AGENTS.md` §2.

### Dframe-2: Calendar or gates?
- **Kind:** the lead chose (CONTEXT §3 item 2, line 177).
- **Options:** the design's four weeks (p.29–30); gates only.
- **Choice:** gates in PLAN, no calendar dates (PLAN line 12).
- **Why:** "Days are limited".
- **What would have broken with another option:** reasoning, not in the docs: a four-week calendar could not fit between the shortlist (4 Dec, brief p.12) and the finals (15–18 Dec).
- **Assumption ids:** A1.
- **File:** `docs/PLAN.md` lines 3–12, 75–79.

### Dframe-3: Three gates instead of the design's two
- **Kind:** we decided (PLAN lines 5–10, 75–79); not recorded in `docs/decisions/`.
- **Options:** the design's "two gates" (p.30 caption); three.
- **Choice:** three (Gate 3 = results frozen after the single test run).
- **Why:** not stated in the docs.
- **What would have broken with another option:** not in the docs.
- **Assumption ids:** none.
- **File:** `docs/PLAN.md`.

## 7. Numbers
| number | what it means | source |
|---|---|---|
| 5 | output fields at the top level | AGENTS.md 15–21; brief p.4 |
| 5 | lanes | AGENTS.md 29–35; design p.1 |
| 4 | candidates in "strictest of four" | design p.20; AGENTS.md 42 |
| 11 | rows in the Conflicts table | design p.4 ("eleven ideas"), counted p.5–7 |
| 100 ms / 30 ms | brief's p95 budget / design's p95 target | brief p.5; design p.21 ("p95 at or under 30 ms") |
| 1,000 / 50 | minimum labelled sessions / minimum human | brief p.5 |
| 25 / 30 / 15 / 15 / 15 % | finals weights | brief p.11 |
| 6 pages, 3 minutes, 20 + 5 minutes | report cap, video cap, presentation + Q&A | brief p.11, p.12 |
| 74 / 39 / 2 / 33 | PLAN steps / [x] / [~] / [ ] at HEAD (working tree: 74 / 40 / 1 / 33) | `grep -c '^### \['` etc. on `git show HEAD:docs/PLAN.md` and on the file, this session |
| 23 | glossary terms | PLAN HEAD 817–839, counted |
| 95 / 6 / 3, version 1.2.0 | catalogue codes / decision lines / counterfactuals | `contracts/reason_codes.toml` at HEAD, counted with `tomllib` this session |
| 515 + 633 = 1,148 | real + generated sessions | SPLITS.json `counts`, `generated`; CONTEXT §1 |
| 0.5 | p_fraud until fusion exists | `engine/score.py` line 225 |
| 1.59 / 4.439 / 5.598 / 8.647 ms over 556 visits | committed latency p50 / p95 / p99 / max | `git show HEAD:results/latency/latency.json` key `total_ms` (committed in `0564db3`) |

## 8. Code excerpts worth showing (each at most ~25 lines)
### The cost matrix and the expected cost
- **Where:** `common/decision_math.py:20-46` at HEAD
- **Anchor:** `# The brief's default cost matrix (brief p.6).`
- **What it shows, line by line:** two dicts are the brief's table (rupees if genuine; share of the amount lost if fraud); `expected_costs` multiplies each by the chance it applies and adds; `_check` refuses p outside [0, 1] and negative exposure.

### The trust score
- **Where:** `common/decision_math.py:63-75`
- **Anchor:** `def trust_score(p_fraud: float) -> int:`
- **What it shows:** clamps the extremes (p = 0 → 100, p = 1 → 0, avoiding log of 0); `math.floor(raw + 0.5)` rounds halves up (B8); clamp to 0–100.

### Fusion not built yet, said in code
- **Where:** `engine/score.py:11-12` and `:35`, `:225`, `:232`
- **Anchor:** `NOT_BUILT = ["fusion"]  # PLAN 2.12: trained on the lanes' outputs over recorded sessions`
- **What it shows:** the honest placeholder: fusion degraded → p = 0.5, novelty floor step-up.

## 9. Tests
- `common/tests/test_decision_math.py`: `test_trust_score_matches_the_designs_worked_examples` (line 18), `test_every_5_points_doubles_the_odds` (23), `test_design_sample_output_numbers_do_not_match_the_formula` (34), `test_expected_costs_follow_the_brief_matrix` (43), `test_reproduces_the_designs_threshold_table` (75), `test_same_risk_different_amounts_different_actions` (82), `test_on_an_exact_tie_the_stricter_action_wins` (88).
- One test worth explaining line by line: `common/tests/test_decision_math.py:48-79` (the boundary formulas in the comment, then `p_star*0.99` gives the milder action and `p_star*1.01` the stricter).
- Freeze: none.
- Command run: none for the frame (the scratch scripts above call the code directly).

## 10. Try it
- `python kya.py --help` (argparse in `kya.py` 323–398) — safe — run 2026-12-12 at `b1a2f6e`; output lists the 24 subcommands (see `0.1.md` §10).
- To reproduce the worked numbers: a `python -c` that imports `common.decision_math` from `D:\KYA` with `.venv` Python (shown in §D).

## 11. What went wrong
| problem | how it was found | fix (commit) | the rule we keep now | source |
|---|---|---|---|---|
| The design's sample output (p.12) pairs `p_fraud` 0.93 with score 28; the formula gives 31 | writing the decision contract (step 0.6) | documented by a test; our example uses consistent numbers (`0956769`) | every decision is audited by `decision_problems()` | LEARNING_LOG line 103; `test_design_sample_output_numbers_do_not_match_the_formula` |

## 12. Lessons (LEARNING_LOG / CONTEXT §7, with line numbers)
- LEARNING_LOG line 102 (0.6 judge answer): "At ₹48,000, even a 2% fraud chance makes a hold cheaper than allowing" — reproduced in §D (p = 0.02, A = 48,000 → hold).
- CONTEXT §7: "Never invent numbers or citations. Search first, cite the source, and mark anything that still needs a primary source."

## 13. Status honesty: what is not built, or in progress
- 2.11 [~] at HEAD ([x] in the uncommitted working tree), 2.13 [~], 2.12 [ ]: no trained p_fraud; p = 0.5 and fusion degraded → every decision is at least step-up; nothing is allowed (`engine/score.py` 35, 225; `scorer-before-training.md` 25).
- Novelty not built: the novelty floor is always step-up (`engine/score.py` 232).
- Not built at all: model B, mixed-session segments, payee origin as its own step, goal drift, hijack moment, susceptibility, agent challenge, intent step-up, payee assurance job, no-name fallback, cross-session memory, reputation and continuity, fusion v1/v2, typology docs, hard mode scheduling, probes, red team, slow lane, test run, metrics, robustness, campaign immunity, show pieces, console, demo, README, report (PLAN [ ] steps above).
- No test metric exists (4.5 not started). Gate 1 not reached.

## 14. Book material ideas
- **Diagrams:** flowchart: log + point-in-time store → 5 lanes → ledger → fusion → p → cost of 4 actions → strictest of four (cost, rule floor, novelty floor, degraded floor) → action, score, reasons; stage-map strip (0–5 with gates 1–3, filled by status); 2×4 cost-matrix heat table; line chart "trust score vs p" with the 5-points-doubles-odds ticks; "decision map" (p vs amount coloured by action) computed from `decision_math`.
- **Toy example idea:** run `expected_costs(0.02, 200)` and `expected_costs(0.02, 48000)` (real output in §D): same risk, different action.
- **Real example from our repo:** design p.12's sample vs the formula (28 vs 31); the p = 0.5 interim behaviour (hold from ₹650, block from ₹3,500).
- **Judge asks:**
  1. "Why does the same trust score give different actions?" → the action weighs p against the amount (design p.20; §D output: p 0.02 → allow at ₹200, hold at ₹48,000).
  2. "Is there an LLM in your scorer?" → no; design p.1, invariant 1, `tests/test_import_boundaries.py:86`.
  3. "What does your system do today without fusion?" → p = 0.5, fusion degraded, at least step-up; rule floors exact (`engine/score.py` 225; `scorer-before-training.md`).
  4. "Which brief requirements conflict with your design?" → 11, each resolved (design p.4–7).
  5. "How much data?" → 515 real + 633 generated = 1,148, 85 human (SPLITS.json).
- **Check yourself:** (1) What score does p = 0.05 give? → 71 (design p.20; script output). (2) Name the four candidates of "strictest of four". → cost-optimal, rule floor, novelty floor, degraded floor. (3) Which finals criterion weighs most? → performance against success metrics, 30% (brief p.11).
- **Rebuild checklist outline:** n/a for the frame.
- **Screenshots needed:** none (optional: the decision card once the console exists).
- **Chart data files:** `...\scratchpad\research\R0-A\p20_out.txt` (threshold table); `data/splits/SPLITS.json` `counts`/`generated` (split bar chart); `results/latency/latency.json` at HEAD.
- **Estimated pages for this chapter:** 3–4 pages per book (one-page summary plus stage map, conflicts table and glossary as an appendix).

## 15. Not computed (wanted, but no source exists)
- The design's two gates' exact text (p.30 diagram not in the text extraction): not found.
- Any test-split metric: not computed (4.5 [ ]).
- Count of held-out screenshot sessions in the test split: not computed (would need reading test membership).

## 16. Looks wrong in the repo (report only, never fix)
- PLAN line 60 (open question "Paid-API budget: ₹0. Local open models through Ollama only") and PLAN 2.4 (HEAD 403: "Models, all local through Ollama at ₹0") still say local-only; CONTEXT §3 item 21 (line 209) and `docs/decisions/agents-on-claude-haiku.md` changed two modes to Claude Haiku.
- PLAN lists three gates (lines 75–79) while the design's caption says "two gates" (p.30); no decision file records the change.
- `results/latency/latency.json` in the working tree changed during this session (uncommitted): `total_ms` p50 1.79, p95 5.083, p99 6.585, **max 97.111** ms (vs committed max 8.647). Not mine; reported because a max near the 100 ms limit will be asked about. Source: `python -c` read of the file this session; `git diff --stat HEAD -- results/latency/latency.json` shows 130 lines changed.
- The glossary lacks terms the books use often (trust score, rule floor, degraded, exposure, step-up).
