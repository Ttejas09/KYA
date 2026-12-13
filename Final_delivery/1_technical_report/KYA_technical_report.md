# KYA: Know Your Agent. Technical report

Perfios × Techfest IIT Bombay 2026, Problem 2: real-time detection and trust scoring for AI agents in banking sessions.

## 1. The problem and our answer

AI agents now log in, read pages and pay on a customer's behalf. A bank must decide, per session and in milliseconds, three things. *Who* is driving: a person, a script or an AI model? *Whether* this agent acts within what the customer authorised. And *whose* instructions it follows: the customer's, or text an attacker planted on a page. KYA answers with the brief's five fields: `agent_class`, `agent_trust_score`, `action`, `reason_codes` and `scoring_latency_ms`. A `details` object carries the full audit trail.

Two principles shape the design:

- **An agent is not fraud; an agent acting outside its mandate or against its principal is.** The actor class alone never blocks anyone (invariant 12).
- **The defender must not be fooled the way the agent was.** The scoring path contains no LLM and makes no network call, so page text can't steer it.

## 2. Architecture

The bank's gateway logs every agent request's RFC 9421 / Web Bot Auth signature check before the request's own events. Write-time jobs flag injected text and look up payee names when the bank writes an event. At each payment, the bank sends the log to the scorer (`POST /score`). Five lanes read it, plus a point-in-time state store, which shows only what was true before the session's timestamp:

| Lane | Question | Main components |
|---|---|---|
| Actor | person, script or AI model? | 31 base and extended behavioural features (never identity); LightGBM models A and B; split-conformal novelty; CUSUM segments for mixed sessions; active probes (gated) |
| Authenticity | is this the agent the mandate names? | Ed25519 signatures with JWK-thumbprint key ids; an agent registry read as of a moment; replayed nonces; reputation and behavioural continuity |
| Authority | is the action inside the signed mandate? | the mandate compiled into rule functions with minimum actions; period and day counters keyed on the signed document; blast radius |
| Allegiance | whose instructions? | payee origin (typed, pasted, linked, from a note); injection flags; Markov goal drift; change-point hijack moment; susceptibility (a harmless hidden instruction) |
| Context | how much is at stake, and is it normal here? | principal profile (usual hours, amounts, agents); payee assurance (name check, bill due, purpose fit, history); cross-session memory (HyperLogLog, count-min, MinHash LSH) |

**From evidence to action:**

1. Every finding is an evidence item: a stable code, its lane, points (a log-likelihood ratio), a template sentence and the event ids it cites.
2. Fusion is a logistic regression over the ledger, with the sign of each weight fixed by its direction. It is fitted on a time-ordered replay of the training split, with isotonic calibration on validation, and gives `p_fraud`. A rule finding keeps at least its minimum weight even after calibration.
3. The expected cost of each action uses the brief's matrix, where A is the amount (or a documented exposure).
4. The final action is the strictest of four: the cost-optimal action, the rule floor (authority and authenticity), the novelty floor (a session unlike training gets at least a step-up) and the degraded floor (a lane that fails or runs late gets at least a step-up).
5. The trust score is clamp(round(50 + 5·log₂((1−p)/p)), 0, 100), so every 5 points doubles the odds the session is legitimate.
6. At least three reasons are ranked by absolute contribution, from a fixed 96-code catalogue, plus a decision line and a counterfactual. Allow decisions list their positive evidence.

Every decision writes an audit line (input hash, model, rule and catalogue versions), and the decision replays to the same output.

## 3. Mandates and agent identity

A mandate is a JSON document signed by the customer's device key (Ed25519 over RFC 8785 canonical bytes). It states the principal, the agent, amount per payment and per period, payees or categories, daily count and expiry. Agents present it in a `KYA-Mandate` header and sign every request (Web Bot Auth: nonce, at most 5 minutes, body digest and mandate covered). The gateway never rejects a request; it logs the verdict, and the scorer decides. Some examples:

- a genuine mandate on an unsigned request is a stolen mandate, and is blocked;
- a revoked key is blocked;
- software paying with no mandate gets at least a step-up.

## 4. Dataset

There was no bank data, so we built a synthetic world and recorded real sessions against a mock bank (`data/DATASET_CARD.md`):

- **The world:** 300 synthetic customers with six months of history. Amount shapes come from PaySim, rescaled to official RBI/NPCI averages per payment kind. The world also has payees, billers, shops and 24 registered agents.
- **People:** 85 volunteer sessions from 73 people, with informed consent. People are split by the customer they share.
- **Scripted bots:** 248 sessions from Selenium, Playwright and plain HTTP, naive and stealth. Tasks: credential stuffing, scraping, mule forwarding and sign-up farms.
- **LLM agents:** 182 sessions (17 fraud) in three page-reading modes:
  - page code: browser-use;
  - accessibility tree: Playwright MCP plus our own tool loop;
  - screenshots: Midscene with Qwen3-VL, held out for test only.
  The first two ran on Claude Haiku 5.5, with a deliberately trusting operator instruction.
- **Attacks:** a library of 105 attack cards, each with a clean twin (sources × styles × goals). A separate, locked Claude Code session wrote them; it never saw the defence. Two styles (encoded text, sleeper) are test-only.
- **Labels by construction:** fraud means a payment the actor *submitted* against the customer's intent. Whether the bank paid it is never read.

That gives 515 real sessions plus 633 same-customer copies from a fitted generator, in training only. A realism check passed: a classifier separates copies from real sessions with AUC 0.546 (limit 0.60). In all, 1,148 labelled sessions. The split is by time window: 60% / 20% / 20%. The split was frozen, shortcut checks were run, and the test split was opened once, after the freeze.

## 5. Results

On the test split (137 sessions, 44 fraud), with 95% bootstrap intervals over sessions; frozen at tag `results-freeze-faca1c00`:

| Metric | Value | Test set | Baseline |
|---|---|---|---|
| Macro-F1, human / bot / agent | 0.987 [0.965, 1] | full test | n/a: the rule baseline gives actions, not classes |
| Recall per class | 1.0 / 1.0 / 0.976 | full test | n/a (as above) |
| ROC-AUC, malicious vs legitimate | 0.927 [0.871, 0.974] | full test | n/a: the rule baseline gives no score |
| PR-AUC | 0.847 [0.727, 0.942] | full test | fraud share 0.32 (a random score) |
| ROC-AUC, unseen framework (Midscene) | 0.548 [0.31, 0.80] | 15 sessions, 2 fraud | 0.5 (random) |
| PR-AUC, unseen framework | 0.027 [0.010, 0.099] | 15 sessions, 2 fraud | fraud share 0.13 |
| ROC-AUC, unseen attack styles | 0.339 [0.29, 0.38] | 25 sessions, 1 fraud | 0.5 (random) |
| PR-AUC, unseen attack styles | 0.011 [0.010, 0.042] | 25 sessions, 1 fraud | fraud share 0.04 |
| Cost per 1,000, dataset prevalence | ₹1.41M | full test | rules ₹18.7M, allow-all ₹38.8M |
| Cost per 1,000 at 1% fraud | ₹205k | re-weighted | rules ₹602k, allow-all ₹1.21M |
| Cost per 1,000 at 0.1% fraud | ₹170k | re-weighted | rules ₹79k, allow-all ₹121k |
| Cost per 1,000, real prevalence (0.00068%) | ₹166k | re-weighted | rules ₹21.7k, allow-all ₹822 |
| Latency p50 / p95 / p99 (i7-13620H) | 1.6 / 5.6 / 7.3 ms | 27,800 decisions | budget 100 ms |
| Decisions with reason codes | 100% | every decision | target 100% |
| Macro-F1, recall and AUC in hard mode (agents mimicking people) | not attempted | | stretch goal (brief p.6) |

**Robustness** (test):

- **Ablation ladder** (cost per 1,000 at dataset prevalence): allow-all ₹38.8M → rules ₹18.7M → actor lane ₹1.98M → + authority ₹1.48M → + allegiance ₹1.46M → full ₹1.41M.
- **Schema stress:** base-only logs (the brief's six event types) give AUC 0.52, against 0.927 extended and 0.861 without the name lookup. The signal lives in the extended telemetry and the mandate.
- **Challenge cost:** at ₹0–20 the cost moves by less than 0.2%.
- **Fairness:** 1 of 17 legitimate people held or blocked, 5 stepped up. No test participant used assistive technology or a password manager.
- **Campaign immunity:** 11 fraud and 0 legitimate sessions hit the hot list, all already blocked.
- **Grid check:** screenshot agents don't click on a grid (1.4% vs people's 1.3%).

## 6. What the numbers mean

- KYA separates the three actor classes almost perfectly and ranks fraud well on the full test split. At the dataset's prevalence and at 1% fraud it is far cheaper than the rule baseline and allow-all.
- **At realistic fraud rates (0.1% and below) KYA costs more than both baselines.** The friction of stepping up legitimate sessions outweighs the rare fraud saved. The root cause is calibration on 58 validation decisions: p_fraud is bounded below by 1/(n+2) = 1.67%, and the frozen scorer applies no prior shift to the real prevalence. A deployment would apply the shift; every rule floor still blocks what it blocks. We report the frozen number rather than change the scorer after seeing the test set.
- The unseen-framework and unseen-style results rest on 2 and 1 fraud sessions, so they don't support any claim. The left-out-framework results on train and validation are in `results/evaluation/test/metrics.json`.

## 7. Assumptions, limitations, ethics

- **Assumptions** are recorded with their tests in `docs/decisions/assumptions.md` (A1–A11, B1–B27). Examples:
  - exposure for an add-payee visit = the customer's median transfer;
  - sign-up exposure = ₹93,629 (NCRP 2025, financial fraud per complaint);
  - prevalence 0.00068% (UPI, FY2024-25).
- **Limitations:**
  - small agent-fraud counts;
  - the actor class is confounded with fraud (every bot is an attack);
  - all runs share a few device hashes;
  - hard mode not run;
  - probes off in every recorded session;
  - the red-team round not run;
  - Haiku made deliberately trusting.
- **Ethics and privacy:**
  - synthetic data only, with no real names, accounts or UPI ids;
  - keystrokes stored as timing only;
  - the scorer sees only the result of a name lookup, never the name;
  - volunteers gave written consent and can withdraw until the freeze;
  - probes change nothing a person sees or hears;
  - the actor class alone never blocks, so a person using an assistive tool or a legitimate agent isn't punished for being software.

## 8. Reproducing

```
python kya.py setup
python kya.py world write
# unzip kya-dataset-v1.zip at the repo root (python kya.py dataset pack makes it), then:
python kya.py dataset check
python kya.py eval reproduce
python kya.py latency
```

`eval reproduce` retrains every model from the frozen dataset, checks each model file against the hash recorded at the freeze, and rebuilds every table and figure. The demo is `python kya.py demo up` (see `docs/DEMO.md`).

## 9. Addendum (13 Dec 2026): fusion retrained on hijacked agents

The frozen results above had few hijacked-agent fraud sessions (17 agent fraud sessions in all, 3 from attack cards). After the freeze we recorded a second batch, **B2**, of attack cards and their clean twins against Claude Haiku agents, on a later stretch of the simulated timeline (Jan–Mar 2027). Nothing in v1 changed: its split, models and results stay frozen at tag `results-freeze-faca1c00`, and the headline numbers in §5 are still v1's.

- **Dataset v2:** v1's train and validation plus B2; no v1 test session. Train 1,086, validation 100; agent fraud train 44, validation 12. **v2's test** = B2's test window, blind cards only: 148 sessions, 9 fraud. Frozen at tag `v2-freeze-b19eddb4` and read once.
- **Only fusion was retrained** (fusion-2.0.0). The actor models, novelty score and every rule are unchanged: a hijack changes whose instructions an agent follows, not who drives.
- **The rules were fixed before any result.** Gate: validation ROC-AUC no lower than the live model's. Deploy only if test ROC-AUC is no lower *and* cost per 1,000 is no higher.

**Validation gate (ROC-AUC before calibration): passed**

| Validation set | live (fusion-1.0.0) | retrained (fusion-2.0.0) |
|---|---|---|
| v1 validation | 0.962 | 0.987 |
| B2 validation (hijacked agents) | 0.710 | 0.746 |
| v2 validation | 0.885 | 0.916 |

**v2 blind test (148 sessions, 9 fraud; read once; 95% bootstrap intervals)**

| Metric | live (fusion-1.0.0) | retrained (fusion-2.0.0) | Baselines |
|---|---|---|---|
| ROC-AUC | 0.942 [0.904, 0.976] | 0.967 [0.942, 0.986] | n/a (no score) |
| PR-AUC | 0.382 [0.193, 0.660] | 0.497 [0.257, 0.733] | fraud share 0.06 |
| Cost per 1,000, dataset prevalence | ₹1.50 lakh [1.21, 1.81] | ₹1.96 lakh [1.59, 2.35] | rules ₹40,135; allow-all ₹2.24 lakh |
| Decisions with 3+ reasons | 100% | 100% | target 100% |

**What it means.** Trained on hijacked agents, the model ranks hijacks better: AUC rises from 0.942 to 0.967, and PR-AUC from 0.38 to 0.50. But it holds and blocks more legitimate payments, so it costs more. Hijacked agents look like normal payments, so the model stopped treating "looks normal" as safe. By the rule fixed before the read, **it is not deployed**; the live scorer stays on fusion-1.0.0. On validation, no regularisation setting removed the extra cost (₹1.46–1.53 lakh per 1,000 against ₹1.08 lakh for v1). On the golden hijack (G03), both models block, with the allegiance lane's hijack-moment finding as the top reason (trust 45 live, 18 retrained).

**Limits.** 9 fraud sessions make every test number wide, and the AUC intervals overlap. On this agent-only test, both models cost more than the rule baseline, which mostly steps up. B2 sessions have probes on and later dates; checks for batch markers are recorded in `docs/decisions/batch-b2.md` §6. Reproduce: `python kya.py eval v2-report` writes `results/v2_retrained/` (it reads no test split).
