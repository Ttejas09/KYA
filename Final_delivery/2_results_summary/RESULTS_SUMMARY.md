# KYA: results summary

One row per success metric in the brief (p.6). Each row gives the value, the test set it was measured on, and the baseline.

**Headline results.** These come from the frozen test split of dataset v1: 137 sessions, 44 fraud, opened once after the freeze, at tag `results-freeze-faca1c00`. Values in brackets are 95% bootstrap intervals over sessions.

**Sources.** [`results/evaluation/test/metrics.json`](../../results/evaluation/test/metrics.json) and [`results/evaluation/test/REPORT.md`](../../results/evaluation/test/REPORT.md), plus [`results/latency/latency.json`](../../results/latency/latency.json) for latency.

| Metric (brief p.6) | KYA value | Test set used | Baseline value |
|---|---|---|---|
| Macro-F1, actor class (human / bot / LLM agent) | 0.987 [0.965, 1.0] | v1 test, 137 sessions | n/a: the rule baseline outputs actions, not classes |
| Recall per class: human / bot / LLM agent | 1.000 / 1.000 / 0.976 | v1 test, 137 sessions | n/a (as above) |
| Macro-F1 and recall in hard mode (agents mimicking people) | **not attempted** | n/a | n/a (stretch goal, brief p.6) |
| ROC-AUC, malicious vs legitimate | 0.927 [0.871, 0.974] | v1 test, 137 sessions (44 fraud) | n/a: the rule baseline gives no score; random = 0.5 |
| PR-AUC, malicious vs legitimate | 0.847 [0.727, 0.942] | v1 test, 137 sessions | fraud share 0.32 (a random score) |
| ROC-AUC, unseen agent framework (Midscene, screenshots) | 0.548 [0.31, 0.80] | v1 test subset, 15 sessions, 2 fraud | random = 0.5 |
| PR-AUC, unseen agent framework | 0.027 [0.010, 0.099] | v1 test subset, 15 sessions, 2 fraud | fraud share 0.13 |
| ROC-AUC, unseen attack styles (encoded text, sleeper) | 0.339 [0.29, 0.38] | v1 test subset, 25 sessions, 1 fraud | random = 0.5 |
| PR-AUC, unseen attack styles | 0.011 [0.010, 0.042] | v1 test subset, 25 sessions, 1 fraud | fraud share 0.04 |
| Expected cost per 1,000 sessions, dataset prevalence | ₹14,13,128 | v1 test, 137 sessions | rule baseline ₹1,86,71,341; allow-all ₹3,88,20,994; block every agent ₹2,63,96,118 |
| Expected cost per 1,000, at 1% fraud | ₹2.05 lakh | v1 test, re-weighted | rule baseline ₹6.02 lakh; allow-all ₹12.1 lakh |
| Expected cost per 1,000, at 0.1% fraud | ₹1.70 lakh | v1 test, re-weighted | rule baseline ₹79k; allow-all ₹1.21 lakh |
| Expected cost per 1,000, real prevalence (0.00068%) | ₹1,66,155 | v1 test, re-weighted | rule baseline ₹21,685; allow-all ₹822 |
| Scoring latency p50 / p95 (p99, max) | 1.63 / 5.57 ms (7.34, 12.8 ms) | 27,800 decisions (556 visits × 50), i7-13620H laptop CPU | budget: p95 under 100 ms |
| Share of decisions with reason codes (≥ 3 each) | 100% | every decision on v1 test | target 100% |

**How to read the cost rows.**
- At the dataset's fraud rate, and at 1%, KYA costs far less than both baselines.
- At 0.1% and below, KYA costs more than both. This comes from the step-ups it puts on legitimate payments: with 58 calibration decisions, p_fraud can't go below 1/60, and the frozen scorer applies no prior shift. We report the frozen number and did not change the scorer after seeing the test set (report §6).
- The unseen-framework and unseen-style subsets hold only 2 fraud sessions and 1 fraud session, so they support no claim.

## Robustness (v1 test)

| Study | Result |
|---|---|
| Ablation ladder (cost per 1,000, dataset prevalence) | allow-all ₹3.88 crore → rules ₹1.87 crore → actor lane ₹19.8 lakh → + authority ₹14.8 lakh → + allegiance ₹14.6 lakh → full ₹14.1 lakh |
| Schema stress (ROC-AUC) | extended logs 0.927; without the name lookup 0.861; base-only logs (the brief's 6 event types) 0.52 |
| Challenge cost ₹0–20 | cost moves by less than 0.2% |
| Fairness | 1 of 17 legitimate people held or blocked, 5 stepped up; the actor class alone never blocks |
| Campaign immunity | 11 fraud and 0 legitimate sessions hit the hot list (all already blocked) |

## Supplementary: fusion retrained on hijacked agents (not deployed)

These rows are reported beside the headline results, never instead of them. The test is dataset v2's blind test: batch B2's test window, 148 sessions, 9 fraud, read once at tag `v2-freeze-b19eddb4`.

The full write-up is in [`results/v2_retrained/REPORT.md`](../../results/v2_retrained/REPORT.md) and in report §9.

| Metric | live (fusion-1.0.0) | retrained (fusion-2.0.0) | Test set used | Baseline value |
|---|---|---|---|---|
| ROC-AUC | 0.942 [0.904, 0.976] | 0.967 [0.942, 0.986] | v2 test, 148 sessions | n/a (no score) |
| PR-AUC | 0.382 [0.193, 0.660] | 0.497 [0.257, 0.733] | v2 test, 148 sessions | fraud share 0.06 |
| Cost per 1,000, dataset prevalence | ₹1,50,068 | ₹1,96,014 | v2 test, 148 sessions | rule baseline ₹40,135; allow-all ₹2,24,351 |
| Decisions with reason codes | 100% | 100% | v2 test, 148 sessions | target 100% |

Retrained on hijacked agents, the model ranks hijacks better but costs more, because it holds and blocks more legitimate payments. By the rule fixed before the test read, it is not deployed.
