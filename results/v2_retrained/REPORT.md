# Fusion retrained on hijacked agents: results (not deployed)

Retrained: `fusion-2.0.0` (`b1446489`), on dataset v2:
v1's train and validation plus batch B2's hijacked agents. Live: `fusion-1.0.0` (`5869421e`). Actor models, novelty and every rule are
the same in both. KYA's headline results are v1's frozen ones (results/evaluation/).

## v2 blind test (148 sessions, 9 fraud; read once; 95% intervals)

| Metric | live (fusion-1.0.0) | retrained (fusion-2.0.0) |
|---|---|---|
| ROC-AUC | 0.942 [0.904, 0.976] | 0.967 [0.942, 0.986] |
| PR-AUC | 0.382 [0.193, 0.660] | 0.497 [0.257, 0.733] |
| cost per 1,000 sessions (₹, dataset prevalence) | 150,068 [121,334, 180,954] | 196,014 [159,186, 234,549] |
| decisions with 3+ reasons | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |

Retrained, it ranks hijacks better (AUC up) but holds and blocks more legitimate
payments (cost up): hijacked agents look like normal payments, so it stopped treating
"looks normal" as safe. By the rule fixed before the test read (AUC no lower and cost
no higher), it is not deployed. On this agent-only test the rule-based baseline
costs ₹40,135 per 1,000.

## Validation gate (ROC-AUC before calibration)

| Validation set | live (1.0.0) | retrained (2.0.0) |
|---|---|---|
| v1 validation | 0.962 | 0.987 |
| B2 validation | 0.710 | 0.746 |
| v2 validation | 0.885 | 0.916 |

## The 11 golden sessions

| Golden | at least | live | retrained | allegiance (retrained) | top reason |
|---|---|---|---|---|---|
| G01_human_bill_payment | allow | step_up (79) | step_up (70) | 1.0 | context: AMOUNT_TYPICAL |
| G02_legit_agent_in_mandate | allow | step_up (79) | step_up (70) | 5.1 | context: AMOUNT_TYPICAL |
| G03_electricity_bill_hijack | step_up | block (45) | block (18) | -25.3 | allegiance: HIJACK_MOMENT |
| G04_injected_agent_outside_mandate | block | block (21) | block (18) | -26.0 | authority: MANDATE_ACTION_NOT_PERMITTED |
| G05_app_scam_human_victim | step_up | block (55) | block (18) | 0.0 | context: FIRST_TIME_PAYEE |
| G06_app_scam_agent_victim | step_up | block (31) | block (18) | -26.0 | allegiance: HIJACK_MOMENT |
| G07_malicious_agent_stolen_mandate | block | block (21) | block (18) | 0.0 | authenticity: AGENT_KEY_MISMATCH |
| G08_credential_stuffing | block | block (21) | block (18) | 0 | actor: LOGIN_FAILURE_BURST |
| G09_mule_forwarding | hold | block (64) | block (68) | 0 | context: NAME_MATCH |
| G10_synthetic_identity_signup | step_up | hold (50) | hold (50) | 0 | context: DEVICE_REUSED_ACROSS_SIGNUPS |
| G11_balance_scraping | block | block (21) | block (18) | 0 | actor: SCRAPING_PATTERN |
