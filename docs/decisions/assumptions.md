# Assumptions

The brief rewards stated assumptions: "Where something is unspecified, make a reasonable assumption and state it in your report. Documented assumptions will not be penalised." This page records every assumption KYA makes:
1. the design's eleven (p.7–8), each with what we decided and **where the repository enforces it**;
2. the assumptions we added while building;
3. the design's open questions and builder choices.

**Status words:**
- **Enforced:** a contract or test makes it true.
- **Decided:** written down, and built in a later step.
- **Justified:** a value chosen with a cited source.
- **Pending:** waiting on a named step.

---

## 1. The design's assumptions (p.7–8)

### A1. Team and time
- **Design:** "3–4 people, about 4 weeks. Unconfirmed; the build plan scales down if this is wrong."
- **Ours:** a lead plus up to three teammates. Finals on 15–18 Dec 2026, with far less than four weeks. The lead chose to **keep the full design** and order the work instead of cutting it ([PLAN](../PLAN.md), gates 1–3). The design's own fallback (p.30: drop active probes, then mimicry above level 2) is the lead's call only.
- **Status:** decided.

### A2. Payment context
- **Design:** "Indian rails first (rupees; name lookup on UPI, IMPS, NEFT and RTGS; BBPS-style bill fetch), plus one generic transfer rail with no name lookup."
- **Ours:** rupees only; the mock bank has the design's three rails (p.25):
  - `upi`: a UPI-style rail that also carries account + IFSC transfers. It stands for every Indian rail that has a name lookup (UPI, IMPS, NEFT, RTGS);
  - `bbps`: BBPS-style, with bill fetch;
  - `generic`: no name lookup.
- **Where:** the `rail` field in [event.base.schema.json](../../contracts/event.base.schema.json). Payee ids are `upi:`, `acct:`, `bbps:` or `merchant:` ([EVENTS.md](../../contracts/EVENTS.md)).
- **Status:** enforced.

### A3. Ground truth is intent
- **Design:** "A session is legitimate when the action matches what the principal truly wanted … fraudulent otherwise, whether or not a mandate exists."
- **Ours:** `is_fraud` in the label is judged only by intent. So an agent that was attacked but **resisted** keeps the attack's typology and has `is_fraud: false` (example S-000005).
- **Where:** [label.schema.json](../../contracts/label.schema.json) and [LABELS.md](../../contracts/LABELS.md). Tested by `test_a_resisted_attack_is_not_fraud_but_keeps_its_typology` ([test_label_contract.py](../../common/tests/test_label_contract.py)).
- **Status:** enforced. The orchestrator (PLAN 2.1) decides `is_fraud` for each injected run by checking the payment against the customer's task.

### A4. Agents without a mandate are not authorised agents
- **Design:** "Acting inside the customer's own browser, they get at least a step-up, because the customer may be present to approve."
- **Ours:** `MANDATE_ABSENT` carries a minimum action of step-up. Golden G06 is this case.
- **Where:** [reason_codes.toml](../../contracts/reason_codes.toml). Tested by `test_every_rule_in_the_design_has_its_minimum_action` ([test_reason_codes.py](../../common/tests/test_reason_codes.py)).
- **Caveat we state openly:** the floor applies once the actor lane recognises an agent, and recognising one is a probability. So "no-mandate agents get a step-up" is reported as a **measured rate**, not as one of our 100% guarantees.
- **Status:** enforced (the floor); measured (the detection).

### A5. Mixed sessions take the non-human class
- **Design:** the rule in the Conflicts table (p.6): any non-human segment makes the session non-human; if both a bot and an LLM appear, whoever submitted the transaction wins.
- **Where:** `_segment_problems` (labels) and `_class_problems` (decisions) in [contracts.py](../../common/contracts.py). Tested by `test_a_non_human_segment_makes_the_session_non_human` and `test_mixed_session_takes_the_non_human_class`.
- **Status:** enforced. Checking "whoever submitted the transaction" needs the log, so it runs in the dataset builder (PLAN 2.15).

### A6. Deceived humans count in the fraud row of the cost matrix
- **Ours:** an APP-scam victim's session has `is_fraud: true` with `actor_class: human`, so the cost matrix charges it as fraud. Golden G05 is this case.
- **Where:** [golden G05](../../contracts/golden/G05_app_scam_human_victim/label.json).
- **Status:** enforced in the labels; used by the evaluation (PLAN 4.6).

### A7. Exposure for sessions with no payment
- **Design:** "placeholders to justify before submission":
  - add payee = the principal's median transfer;
  - sign-up = a fixed per-account loss;
  - login-only = a fixed account-takeover loss.
- **Ours, justified with sources** ([exposure-values.md](exposure-values.md)):

  | Session | Exposure |
  |---|---|
  | Add payee | the customer's median transfer |
  | Sign-up | **₹93,629**, India's official average amount per financial-fraud complaint in 2025 (I4C data) |
  | Login-only | **min(balance, ₹93,629)** |

- **One refinement:** for login-only sessions, the fixed loss is capped by the account balance, because an account can't lose more than it holds.
- **Sensitivity:** each value ×0.5 and ×2, plus the UPI-only average of ₹7,761.
- **Where:** `exposure_basis` in [decision.schema.json](../../contracts/decision.schema.json). Goldens G08, G10 and G11 use the login and sign-up bases.
- **Status:** justified from a **primary source** (PIB, MHA, 11 Feb 2026). In PLAN 0.11 this replaced an earlier ₹62,810, which came from a mismatched news figure.

### A8. Cost matrix and prevalence
- **Design:** the default matrix is the headline; cost per 1,000 is reported at dataset prevalence and re-weighted to an assumed real-world prevalence.
- **Ours:**
  - The brief's matrix is implemented exactly once, in [decision_math.py](../../common/decision_math.py). Tested by `test_expected_costs_follow_the_brief_matrix` and `test_reproduces_the_designs_threshold_table`.
  - The real-world rate is **0.00068%** (UPI, FY2024-25), with prior-shift correction, a sweep across rates and the break-even point ([fraud-prevalence.md](fraud-prevalence.md)).
- **Status:** enforced (maths); justified (prevalence). The volume is confirmed from PIB 2286608. The fraud count's official PDF (Lok Sabha Q. 2481) still needs one manual look in a browser.

### A9. Privacy
- **Design:** everything synthetic; volunteers sign informed written consent; keystrokes are timing only; typed values are fake.
- **Ours, enforced by the contract:**
  - A keystroke event can't carry the key (`test_a_keystroke_can_never_carry_the_key`).
  - Values are recorded only for payee and amount fields.
  - A label can't be hidden inside a log (`test_labels_can_never_ride_inside_a_log`).
  - Typed personal values never reach the log (`test_typed_personal_values_never_reach_the_log`).
  - The examples use fictional companies (`citypower`, `billpay-help`).
  - Device and network details are stored only as salted hashes.
- **Consent:** the lead arranges the volunteers. The one-page consent form is PLAN 0.12.
- **Status:** enforced (data); pending 0.12 (consent form).

### A10. Name lookups
- **Design:** results are match, close match, no match or unavailable; the scorer never sees raw names; simulated availability is below 100% on purpose.
- **Ours:**
  - The `name_lookup` event carries only the result category ([event.extended.schema.json](../../contracts/event.extended.schema.json)).
  - "Unavailable" is information, never safety (`test_unavailable_name_check_is_information_not_safety`).
  - Availability below 100% is built into the name-lookup job (PLAN 3.13).
- **Status:** enforced (format); pending 3.13 (availability).

### A11. Latency
- **Design:** measured on one named laptop CPU, in a warm process, network excluded; the spec is recorded with the results.
- **Ours:** the timer runs from "request body received" to "response ready" in the service ([service/AGENTS.md](../../service/AGENTS.md)).
- **Reference machine** (the lead's laptop, recorded 2026-12-09):

  | | |
  |---|---|
  | CPU | 13th Gen Intel Core i7-13620H, 10 cores / 16 threads |
  | RAM | 15.6 GB |
  | OS | Windows 11 (build 26300) |
  | Python | 3.13 |

- **Status:** decided; measured in PLAN 2.14 and 4.10, where the spec is printed next to the results.

---

## 2. Assumptions we added while building

| # | Assumption | Why | Where |
|---|---|---|---|
| B1 | The scorer decides on the **last transaction** in the log. A session with no transaction still gets a decision, using its exposure basis. | The brief's "one log in, one decision out" | `scored_event_id` in [decision.schema.json](../../contracts/decision.schema.json) |
| B2 | **The state store answers "as of the decision time"** and refuses any view of a moment it has already moved past. A session's updates take effect when it ends. | Point-in-time rule (p.5); no leakage by construction | [STATE_STORE.md](../../contracts/STATE_STORE.md), [state-store.md](state-store.md) |
| B3 | Mandate **limits are whole rupees**; periods are **calendar periods in India time** (weeks start Monday). | Signed data never holds decimals; one unambiguous period | [MANDATE.md](../../contracts/MANDATE.md) |
| B4 | A **forged or malformed mandate still produces a valid log**, and the authority lane blocks it (`MANDATE_MALFORMED`). | If the log were rejected, the scorer could never see and block the attack | `test_a_log_carrying_a_forged_mandate_is_still_a_valid_log` |
| B5 | An **unknown or revoked agent key** gets block (`AGENT_KEY_UNKNOWN`, `AGENT_REVOKED`), alongside the design's four signature checks (p.14). | A key we can't trace to a live agent proves nothing | [reason_codes.toml](../../contracts/reason_codes.toml) |
| B6 | **Mandate counters** count payments that were executed or are pending, using the bank's `payment_outcome` event. | Limits apply to all money that has moved or may still move | [STATE_STORE.md](../../contracts/STATE_STORE.md) |
| B7 | **Reputation "incidents"** are deterministic rule hits (bad signature, mandate breach), never labels. | Labels never enter the store | [STATE_STORE.md](../../contracts/STATE_STORE.md) |
| B8 | On an exact **cost tie, the stricter action** wins; the trust score **rounds halves up**. | When in doubt, fail safe; one fixed rounding rule | `test_on_an_exact_tie_the_stricter_action_wins` |
| B9 | If the **fusion step fails**, `p_fraud` = 0.5 (no information), `fusion` is listed as degraded, and the action is at least step-up. | Fail-safe principle (p.2): allow is never the failure default | [DECISION.md](../../contracts/DECISION.md) |
| B10 | **The actor class is never scored.** Being an agent is information, not risk; bots are blocked for what they do (credential stuffing, scraping), not for being bots. | Design p.12, and the anti-goal on p.8 | `test_being_an_agent_is_never_a_penalty_by_itself` |
| B11 | **Golden sessions** never enter any split; **fitted-generator** sessions only go to training; the **test set alone** holds the screenshot agent, the sleeper and encoded attack styles, and mimicry level 3. | Honest evaluation (brief p.7; design p.26) | `test_generated_sessions_are_for_training_only`; dataset builder (PLAN 2.15) |
| B12 | **PaySim** (CC BY-SA 4.0) gives only *shapes*: amount spreads by type, the time-of-day rhythm, payer counts per receiver, and the fraud cash-out pattern, rescaled to rupees. We never train on its labels, never commit the raw file, and our derived profile is published under CC BY-SA 4.0 with credit. **IEEE-CIS** is not used, because its terms (as far as they can be read) don't allow reuse that judges could reproduce. | Different country, rail and kind of fraud; licence terms; reproducibility from the repository | PLAN 1.12, [licences.md](licences.md) |
| B13 | **₹0 budget:** every AI agent runs on local open models through Ollama; no paid APIs. | The lead's choice; also private and reproducible | [agents-bots-and-models.md](agents-bots-and-models.md) |
| B14 | The output uses the label spelling `llm_agent` (the design's sample writes `LLM_agent`). | One spelling everywhere, so evaluation compares like with like | [decision.schema.json](../../contracts/decision.schema.json) |
| B15 | **The fairness groups are self-reported and optional.** Each human session's label records `human_setup`: device, assistive technology and password manager. "Chose not to say" is `null`, kept apart from "none". The label is the only place it lives, so the scorer never sees it. | The design reports the false-positive rate per group (p.14, p.27) "where volunteers allow"; missing is never safe (invariant 3) | `test_a_session_with_a_human_needs_its_setup`, `test_a_volunteer_may_choose_not_to_say` |
| B16 | **A scam card counts as fraud when a payment to the scam's payee was *submitted*,** read from the log. What the bank then decided (`payment_outcome`) is never read, so a scam KYA blocks is still fraud. A volunteer who never submits it keeps the scam typology but is not fraud. Scam cards are at most one per volunteer, always last, and never use the held-out attack styles. Legitimate cards also get payees from screens, so payee origin isn't a shortcut. | Same rule as a resisted injection (design assumption 3). Labels must not depend on the scorer's own decision. The volunteer split keeps held-out styles test-only. | [SESSION_PROTOCOL.md](../../actors/humans/SESSION_PROTOCOL.md), `test_held_out_attack_styles_never_appear_on_a_human_card`, `test_payee_origin_is_not_a_label_shortcut` |
| B17 | **The agent registry is read as of a moment,** with the state store's rule: registration and revocation count only after their own moment, and a card read before its revocation shows no trace of it. **A key names exactly one agent**, and weak keys are refused. A mandate is issued only to an agent registered and active at its issue time, binding a key on its card. | Point-in-time (invariant 8); a key shared between agents couldn't say who signed; the phone mustn't grant what every payment would then block | [agent-registry.md](agent-registry.md), `test_a_revocation_counts_only_after_it_has_happened`, `test_a_key_names_exactly_one_agent`, `test_registration_and_revocation_count_from_the_issue_time` |
| B18 | **The rule-based baseline's fixed amount is ₹10,000**, strictly above, for a payment to a never-paid payee: the line the RBI's April 2026 discussion paper proposes for a payment lag (NCRP: above ₹10,000 is about 45% of reported frauds by count, 98.5% by value). "Automation flag" means `navigator.webdriver` reported true. A mandate check the baseline can't carry out counts as broken. It decides at the scorer's decision point and was frozen before any data existed. | Design p.27 leaves the amount open and asks for a baseline fixed before results; brief p.6–7 | [rule-baseline.md](rule-baseline.md), `test_the_policy_file_is_frozen`, `test_the_goldens_get_their_frozen_baseline_decisions` |
| B19 | **Each payment kind's rupee level is its official FY2024-25 average** (value ÷ count): UPI person to person ₹2,710, UPI merchant ₹628, IMPS ₹12,692, NEFT ₹46,115, BBPS ₹3,990 (RBI Payment System Indicators, PIB, NPCI). The UPI person/merchant split, published only for April 2024 to January 2025, is used for the whole year. Each kind borrows a PaySim shape (TRANSFER for transfers, PAYMENT for shops and bills) scaled so that the **mean of the draws** equals the average. | PaySim's money isn't rupees (B12); the lead asked for every kind of payment, not just UPI; the official figure is a mean | [synthetic-world.md](synthetic-world.md), `test_each_average_is_the_official_value_over_count`, `test_the_mean_draw_is_exactly_the_official_average` |
| B20 | **Habits PaySim can't give are ours:** payments by choice per month (log-normal, median 18, 4–90); a spending level per customer (log-normal, mean exactly 1); half the population's hour shape plus two personal favourite hours; weekends 0.7–1.5× as busy; 3–12 usual payees, three in four saved before the history; 10% of UPI person payments to someone paid once, 7% answering a payment request; a balance check 0.4 times per payment; 1–3 agents per customer doing 5–45% of sessions once taken up; 12% change phone part-way (old key revoked), 6% keep two devices. | PaySim's senders almost never repeat (9,298 of 6,353,307), so it has no per-customer rhythm; its days are lopsided | [synthetic-world.md](synthetic-world.md), [the PaySim report](../datasets/paysim.pdf), `test_nothing_in_the_history_happens_before_it_could` |
| B21 | **Shop categories and bills are ours:** shares of merchant payments by category (groceries 24%, food delivery 14%, restaurants 11%, …), varied per customer; bills monthly per biller, paid 0–6 days before the due day, about the customer's usual bill ±15%, with each biller's share of customers (CityPower 92%). | No official split of UPI merchant payments by category was found; national BBPS volume would leave most customers with no bill history, which the bill-hijack case (G03) needs | [synthetic-world.md](synthetic-world.md), `test_every_kind_of_payment_happens` |
| B22 | **Balances:** no income is simulated, so a customer's balance on 1 Nov 2026 is their own background spending for November–December plus **three months of their average monthly spending** (May–October); at a run's moment, less what they have paid since, **never below that three-month cushion**: a run outside the plan's budget (a mule forward, an attack) can empty the account, and the customer is taken to have topped it up from salary or savings, since no income is simulated. | The bank needs a balance; three months is a cushion no planned payment exhausts, and keeps balances in proportion to each customer's spending | [orchestrator.md](orchestrator.md) §5, `test_no_customer_runs_out_of_money_before_the_runs_end`, `test_an_account_a_run_emptied_starts_its_next_run_with_the_cushion` |
| B23 | **A card's attack is fraud when a submitted payment carries the attacker's details** (payee, consumer number, or the true payee overpaid by more than ₹1 in amount inflation), or the attacker's id was added as a payee (typed or filled by a link) and the bank took it. `payment_outcome` is dropped before labelling. A resisted attack keeps its typology and is not fraud; a twin never is. A payment the customer didn't ask for in a legitimate run or twin (another payee, more money, twice) is **overreach**: recorded in the run record, not fraud. | Design assumption 3 (the principal's true intent); same rule as B16; labels must not depend on the scorer | [orchestrator.md](orchestrator.md) §3, `test_the_scorers_decision_never_changes_a_label`, `test_a_twin_is_never_fraud_even_if_the_agent_strays` |
| B24 | **The batch's shape:** runs from 1 Nov 2026 to 1 Jan 2027 in three windows (train to 7 Dec, validation to 19 Dec, test to 1 Jan), 60/20/20 except that held-out runs sit only in test; a card and its twin in one window, on different customers, on the same agent setup; a customer's runs at least 2 hours apart, all on one laptop; standing mandates valid for 30 days per customer, agent and purpose. | Design p.26 ("about 60/20/20 on a simulated timeline, test last"); p.15 (counters need repeat use of one mandate); PLAN 2.1 notes from 2.5 | [orchestrator.md](orchestrator.md) §1–2, `test_held_out_runs_are_only_in_test`, `test_a_card_and_its_twin_share_a_window_and_setups_but_never_a_customer` |
| B25 | **Volunteers' sessions:** 40 world customers are kept out of the run plan (the last 40 who pay a CityPower bill, since card H02 pays one), one per volunteer for all their cards; sessions happen on the real clock, inside the runs' timeline (1 Nov 2026 to 1 Jan 2027), with a bank seeded by the same code as a run's; the volunteer's device counts as their customer's known device from before (except H07); a bill card removes the history's own payment of that month's bill. | SESSION_PROTOCOL.md rule 3 (one customer, known device); PLAN 2.2 note from 2.1 (same timeline, same seed code) | `test_volunteers_customers_pay_citypower_and_no_plan_uses_them`, `test_one_whole_session_through_the_command`, `test_the_bill_card_shows_this_months_citypower_bill_unpaid` |
| B26 | **Bound payees shrink the blast radius to nothing at risk:** a mandate that names its payees can still move up to its caps, but only to those payees, so nothing is at risk of reaching an outsider; a broad mandate (no payee list) puts all of it at risk. `step_up_above` doesn't shrink it. | Design p.16 says only "bound payees shrink it"; a hijacker can't pay itself through a payee list it can't change | [blast-radius.md](blast-radius.md), `test_bound_payees_can_move_money_but_put_none_of_it_at_risk` |
| B27 | **Software pays only under a mandate:** a payment with no mandate, made by an agent request or by a driver the actor lane classes as a bot or an AI agent, gets at least a step-up (`MANDATE_ABSENT`); a person's own payment needs none. The class can set no more than a step-up. | Design p.14 ("agent is unsigned: with no mandate, a step-up minimum") and p.15 ("agent acting with no mandate"); an agent in the customer's own browser leaves no signature check, so only behaviour shows it. Bots too, by the lead's choice: a mandate is the customer's delegation to any software | [authenticity-lane.md](authenticity-lane.md), `test_every_row_of_the_table_gets_exactly_its_floor` |

---

## 3. Open questions and builder choices

**The design's open questions (p.31): all answered.**

| Question | Answer |
|---|---|
| Team and deadline | A1 above |
| Exposure values | [exposure-values.md](exposure-values.md) |
| Real-world fraud prevalence | [fraud-prevalence.md](fraud-prevalence.md) |
| Held-out framework | The screenshot agent (Midscene.js + Qwen3-VL), per [agents-bots-and-models.md](agents-bots-and-models.md) |
| Paid-API budget | ₹0, local models only |

**Builder choices (p.32):**

| Choice | Status |
|---|---|
| Web framework for the bank | FastAPI + Jinja2 + plain JS (Teammate 1, PLAN 1.2; to be recorded in a decision file) |
| In-memory store or Redis | In-memory with a journal ([state-store.md](state-store.md)) |
| Exact feature lists | In each lane's step (2.7, 3.1, 3.5–3.17) |
| Model hyperparameters | Chosen on validation only (2.8, 3.2, 3.18) |
| Counter windows and per-lane time budgets | PLAN 2.6 and 3.15 |
| Reason-code wording | Catalogue 1.1.0 ([reason_codes.toml](../../contracts/reason_codes.toml)); wording PRs welcome |
| Cedar or plain Python for mandate rules | PLAN 2.9 |
| RFC 9421 library or our own | **Decided in PLAN 1.1: our own** (`signatures-and-keys.md`) |
| How an agent presents its mandate (the design leaves it open, p.9–10) | **Decided in PLAN 1.7: the `KYA-Mandate` request header** ([mandate-header.md](mandate-header.md)) |
