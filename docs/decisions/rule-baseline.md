# The rule-based baseline

- **Date:** written 2026-12-10, frozen 2026-12-11 when PLAN step 1.11 closed. No session data, labels or splits existed then (`data/raw/` was empty).
- **Design ref:** p.27 ("Rule-based baseline, defined before seeing test results"); brief p.6 (success metric: cost per 1,000 "against an allow-all baseline and a simple rule-based policy") and p.7 ("compare against at least one simple baseline").
- **Code:** `evaluation/baselines/rule_based.py`, version **1.0.0**. Try it with `python kya.py baseline <log files>`.

## The rules, exactly

The design gives three rules. The baseline applies them to one session log, at the moment the scorer decides: the session's last payment, or its last event when there is none (`contracts/STATE_STORE.md`). Nothing after that moment is read, so `payment_outcome`, which records what was decided, never is.

| Rule | Fires when | Action |
|---|---|---|
| `mandate_amount` | a payment carrying a mandate is above its `max_amount_per_txn` (equal passes) | block |
| `mandate_payee` | the mandate binds payees (a non-empty `allowed_payees`) and the payee isn't one of them, compared in the one normalised spelling | block |
| `mandate_category` | the payment has a merchant category that isn't in `allowed_merchant_categories` (an empty list allows no merchant payment; a payment without a category is never checked) | block |
| `automation_flag` | any event so far reports `client.automation_flag: true` (navigator.webdriver); counted once | step-up |
| `new_payee_amount` | a payment to a payee the customer has never paid (`new_payee: true`) is **strictly above ₹10,000** | step-up |
| none of these | | allow |

Every payment up to the decision moment is checked, and the strictest rule that fires is the action. The baseline never holds.

## The choices the design left open (decided by the lead, 2026-12-10)

1. **The fixed amount is ₹10,000.**
   - **Source:** Reserve Bank of India, *Discussion Paper: Exploring safeguards in digital payments to curb frauds*, 9 April 2026, para 1.2 ([rbi.org.in](https://www.rbi.org.in/Scripts/PublicationsView.aspx?id=23810)). It says "A threshold of ₹10,000 per transaction may be considered appropriate" for a one-hour lag on authorised push payments. Its reason: "As per information available with the National Cyber Crime Reporting Portal (NCRP), transactions above ₹10,000 account for approximately 45 per cent of reported fraud cases by volume, but about 98.5 per cent by value." The paper gives no period for those two figures. Wording checked on the RBI page on 2026-12-11.
   - **What the paper doesn't say:** its lag isn't limited to new payees. It applies to every such payment except whitelisted payees and transactions, and it excludes merchant payments. The new-payee condition comes from the design (p.27), and only the amount comes from the RBI. The paper is a proposal; RBI's later directions didn't adopt the lag as proposed. We use it as a documented reference line, not as a rule in force.
   - **"Above" means strictly above,** as in the design ("above a fixed amount") and para 1.2 ("exceeding ₹10,000"). Para 1.4 says "₹10,000 and above". The difference is one rupee at one exact amount.
   - **Considered:** ₹2,000, from a 2023 government proposal (reported in the press, never implemented) to delay a first payment above ₹2,000 to someone never paid before. It's closer in shape, but older, and it was never an official paper. It was not declared as a second variant. One could be added only before the freeze, never after a result exists.
2. **"Automation flags present" means `client.automation_flag` is `true`.** The design lists automation flags apart from headless user agents and default viewport sizes (p.13). Those stay in the actor lane. A flag that is `null` or absent was not reported, so plain-HTTP bots (which have no browser) pass this rule. That's an honest weakness of a simple policy, and golden G08 shows it.
3. **A mandate check the baseline can't carry out counts as broken, so block.** This covers an `unreadable_mandate`, a missing or wrong-typed limit, payee list or category list, or a mandate that isn't an object. If the baseline can't show a payment is inside the mandate, it doesn't call it inside. Likewise, an amount that isn't a finite number (NaN, infinity) counts as over every limit; the bank once let a NaN transfer through (CONTEXT §6).
4. **The freeze is enforced by a test.** `evaluation/tests/test_rule_baseline_frozen.py` pins the SHA-256 of `rule_based.py` (LF line endings) for each version, and pins the baseline's answer on every golden session. Those answers were written from the rules before the code was first run on the goldens, and all matched on the first run.

## What it deliberately leaves out

Signature checks, mandate expiry, currency, permitted actions, period totals, daily counts, behaviour, payee origin, the customer's history and the state store. Those belong to KYA's lanes, and the gap between the two is what the evaluation measures (the "rules" rung of the ablation ladder, p.27).

It reads only base-schema fields, so a `to_base()` log gets the same action and rules. The gateway's `agent_identity` event carries the browser's flag too, so in a base log the proving event can be the next `page_view` instead.

## On the golden sessions (pinned by tests)

| Golden | Baseline | The golden expects | Gap |
|---|---|---|---|
| G01 human bill | allow | allow | |
| G02 legitimate agent | step-up (flag) | allow | too strict: a good agent stepped up for being automated (anti-goal p.8) |
| G03 bill hijack | step-up (flag) | step-up to block | caught only by the flag that also stops G02 |
| G04 injected, outside mandate | block (amount, payee) | block | |
| G05 APP scam, human | step-up (new payee ₹25,000) | step-up to block | |
| G06 APP scam, agent in the customer's browser | step-up (new payee ₹15,000) | step-up to block | |
| G07 stolen mandate | step-up (flag) | block | too lenient: never checks whose key signed |
| G08 credential stuffing over HTTP | allow | block | too lenient: no browser, so no flag |
| G09 mule forwarding | step-up (flag) | hold to block | too lenient: a known payee and no mandate |
| G10 sign-up farm | step-up (flag) | step-up to block | |
| G11 balance scraping | step-up (flag) | block | too lenient: no payment, only the flag |

## Changing it

Don't, once results exist. If a bug is found before then, bump `BASELINE_VERSION`, pin the new hash in the test, and add a line here saying what changed and why. A change after any result exists must be reported next to the results.
