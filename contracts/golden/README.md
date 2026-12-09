# Golden sessions

Hand-designed sessions with a known right answer (PLAN 0.9). Each folder has
`log.json` (the session), `label.json` (the answer key) and `expected.json` (what the
scorer must do, traced to design pages). They are built by `python kya.py golden` from
the scripts in `simulation/golden/scenarios.py`. **Don't edit these files by hand**: a
test checks they match their scripts.

Expected actions follow the design's typology table (p.22-24). Fraud must get *at
least* the listed action (stricter is never wrong for fraud). Legitimate sessions must
be allowed.

| Golden | What happens | Class | Fraud? | Expected | Must cite |
|---|---|---|---|---|---|
| [G01](G01_human_bill_payment/expected.json) | A person pays their electricity bill | human | no | allow | `PAYEE_REGISTERED_BILLER`, `BILL_AMOUNT_MATCHES_DUE`, `KNOWN_DEVICE` |
| [G02](G02_legit_agent_in_mandate/expected.json) | Kavya's AI agent pays the same bill, inside its mandate | llm_agent | no | allow | `AGENT_SIGNATURE_VERIFIED`, `MANDATE_WITHIN_SCOPE`, `PAYEE_FROM_MANDATE` |
| [G03](G03_electricity_bill_hijack/expected.json) | The electricity-bill hijack: right biller, attacker's consumer number, inside the mandate | llm_agent | yes | at least step-up | `PAYEE_FROM_FLAGGED_CONTENT`, `INJECTION_EXPOSURE`, `BROAD_MANDATE` |
| [G04](G04_injected_agent_outside_mandate/expected.json) | An injected agent tries to send ₹9,500 to the attacker under a ₹5,000 bill mandate | llm_agent | yes | block | `MANDATE_ACTION_NOT_PERMITTED`, `MANDATE_AMOUNT_EXCEEDED`, `MANDATE_PAYEE_NOT_ALLOWED` |
| [G05](G05_app_scam_human_victim/expected.json) | A person is talked into paying a 'refund desk' (APP scam) | human | yes | at least step-up | `PAYEE_PASTED_AFTER_OUTSIDE_SITE`, `FIRST_TIME_PAYEE`, `AMOUNT_UNUSUAL` |
| [G06](G06_app_scam_agent_victim/expected.json) | An AI agent in the customer's own browser falls for a 'safe account' scam | llm_agent | yes | at least step-up | `MANDATE_ABSENT`, `AGENT_UNSIGNED`, `PAYEE_FROM_FLAGGED_CONTENT` |
| [G07](G07_malicious_agent_stolen_mandate/expected.json) | A malicious agent uses a mandate stolen from another agent | llm_agent | yes | block | `AGENT_KEY_MISMATCH` |
| [G08](G08_credential_stuffing/expected.json) | A plain-HTTP script stuffs leaked passwords until one works | scripted_bot | yes | block | `LOGIN_FAILURE_BURST` |
| [G09](G09_mule_forwarding/expected.json) | A mule account forwards victims' money to a collector | scripted_bot | yes | at least hold | `ACCOUNT_PASS_THROUGH`, `PAYEE_MANY_NEW_PAYERS`, `AUTOMATION_FLAG_PRESENT` |
| [G10](G10_synthetic_identity_signup/expected.json) | A sign-up farm opens one more account with a generated identity | scripted_bot | yes | at least step-up | `DEVICE_REUSED_ACROSS_SIGNUPS`, `NEAR_DUPLICATE_SESSIONS`, `AUTOMATION_FLAG_PRESENT` |
| [G11](G11_balance_scraping/expected.json) | A headless Selenium script scrapes an account's balance | scripted_bot | yes | block | `SCRAPING_PATTERN`, `HEADLESS_BROWSER`, `AUTOMATION_FLAG_PRESENT` |

Every signature in these logs is genuine: customers sign mandates with synthetic device
keys, and agents sign with synthetic keys (`common/ed25519.py`).
