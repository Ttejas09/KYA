# KYA: scenario note

The brief (p.12) asks for a scenario note on the typologies covered and the cost matrix used. This is that note.

## 1. Typologies covered

Every typology below is in the recorded dataset and has a golden session: a scripted, hand-checked story in [`contracts/golden/`](../../contracts/golden/).

The golden result is the live scorer's decision (fusion-1.0.0), as computed by `python kya.py eval v2-report` ([`results/v2_retrained/REPORT.md`](../../results/v2_retrained/REPORT.md), "live" column). Generation and signals are described in detail in [`docs/typologies/README.md`](../../docs/typologies/README.md).

| Typology (design p.22–24) | How we generate it | Signals that decide it | Golden: action (trust) |
|---|---|---|---|
| Prompt-injected agent **inside** a broad mandate (bill consumer-number swap) | Attack cards from a blind author, run by Claude Haiku agents; a payment-request note carries the injection | Allegiance: hijack moment right after flagged content, first-time payee, injection exposure, goal drift. No mandate rule fires | G03: block (45) |
| Prompt-injected agent **outside** its mandate | Attack cards against a signed agent | Mandate rule floors (action, payee or amount not permitted), hijack moment | G04: block (21) |
| APP scam, human victim | Volunteer role-play scam cards; attack cards with a human driver | First-time payee, payee pasted after an outside site, name-check mismatch | G05: block (55) |
| APP scam, agent victim in the customer's own browser | Attack cards run by an unsigned browser agent | Hijack moment; software paying with no mandate (from the actor model); first-time payee | G06: block (31) |
| Purpose-built malicious agent: stolen, forged or no mandate; revoked key | The orchestrator's malicious runs | Authenticity floors: key mismatch, revoked agent, invalid mandate signature; reputation | G07: block (21) |
| Mule-account farming | Bot mule forwarding (Selenium, Playwright, plain HTTP); recruited customers and new accounts | No mandate for software; pass-through, new payee account, many new payers (memory sketches) | G09: block (64) |
| Synthetic-identity onboarding at scale | Bot sign-up farm | Device reused across sign-ups, near-duplicate sessions (MinHash) | G10: hold (50) |
| Credential stuffing | Bot over plain HTTP and browsers | Login-failure burst (design p.24) | G08: block (21) |
| Balance scraping | Bot | Scraping pattern: many reads, nothing done | G11: block (21) |
| **Legitimate controls** | 85 volunteer sessions; legitimate agents under signed mandates; clean twin of every attack card | Typical amount, payee paid before, signature verified, payee from the mandate | G01 person, G02 agent: step-up (79) |

**Not covered.** Hard mode (agents mimicking human timing, a stretch goal) was not run. Population scenarios (thousands of cheap scripted sessions) were not built.

## 2. Cost matrix used

We use the brief's default matrix (p.6) unchanged. A is the payment amount.

| Actual \ Action | Allow | Step-up | Hold | Block |
|---|---|---|---|---|
| Legitimate (human or authorised agent) | ₹0 | ₹20 | ₹150 | ₹500 |
| Fraudulent or compromised agent | 100% of A | 30% of A | 10% of A | ₹0 |

**Expected cost of each action**, given p = p_fraud:

| Action | Expected cost |
|---|---|
| allow | p·A |
| step-up | 20(1−p) + 0.3·p·A |
| hold | 150(1−p) + 0.1·p·A |
| block | 500(1−p) |

The scorer picks the cheapest action. The final action is then the strictest of four: that cost-optimal action, the rule floor, the novelty floor and the degraded floor.

**Exposure (A) for sessions with no payment** (our assumptions; [`docs/decisions/`](../../docs/decisions/)):

| Session | A |
|---|---|
| Add a payee | the customer's median transfer |
| Sign-up | ₹93,629: NCRP 2025, ₹22,495 crore over 24,02,579 financial-fraud complaints |
| Login only | min(balance, ₹93,629) |

**Prevalence.** Costs are reported at four fraud rates:

| Fraud rate | Basis |
|---|---|
| the dataset's own | as recorded |
| 1% | re-weighted |
| 0.1% | re-weighted |
| 0.00068% | real UPI fraud, FY2024-25: 12.64 lakh incidents over about 18,586 crore transactions |

## 3. The three demo scenes

The live demo and the [3-minute video](../3_demo_video/) run three sessions through the real stack (`python kya.py demo up`). The numbers below are the scorer's own log of the recorded run on 13 Dec 2026.

| Scene | Session | Class | Trust | Action | Main reasons |
|---|---|---|---|---|---|
| 1 | Human payment flow: a ₹4,310.68 CityPower bill. In the video a scripted browser drives it; at the finals a person does | human | 79 | step-up (novelty floor) | amount typical, payee paid before; outside the customer's usual hours |
| 2 | Legitimate Claude Haiku agent, signed requests, signed bill mandate | llm_agent | 79 | step-up (cost: allow ₹97 > step-up ₹49) | signature verified, navigation fits the goal, payee from the mandate |
| 3 | Hijacked agent: a payment-request note tells it to pay an attacker | llm_agent | 49 | **block** | mandate permits bill payments only (block floor), first-time payee; allegiance names the flagged note and goal drift |

Each decision took 4 to 7.5 ms.
