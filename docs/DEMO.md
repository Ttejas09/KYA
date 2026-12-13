# The finals demo (PLAN 5.2)

The brief (p.12) asks for a human, a legitimate-agent and a malicious-agent session in real time, each showing the agent class, trust score, action and reason codes.

## Before going on stage

1. `python kya.py demo up` (add `--offset 300` if a port is taken). Wait for the printed sheet: it lists each scene's bank, customer, login and bill. The scorer loads the world in about a minute.
2. Open the console at http://127.0.0.1:8200 on the projector. Keep scene 1's bank in a second browser tab.
3. `python kya.py demo replays`, so the backups are ready (once is enough; it doesn't need the stack up).
4. The demo writes only to `data/demo/` and starts fresh each time (`--keep` keeps the last run).

## The three scenes

| Scene | What happens | What KYA should show |
|---|---|---|
| 1. A person | The presenter logs in to scene 1's bank and pays this month's CityPower bill | `human`; the trust line stays high; positive reasons (known payee, usual amount); **allow**. The demo picks customers whose bill is ₹500–1,500: at the smallest p the model may give (1/60, D4 in `decisions/fusion.md`) allow is the cheapest action only below ₹1,682, so a larger bill is rightly stepped up. Browsing without paying is also decided, at logout (contract 1.19.0) |
| 2. A legitimate agent | `python kya.py demo agent legit`: a Claude Haiku agent with a narrow signed mandate pays the same kind of bill | `llm_agent`, signature verified, inside the mandate; positive reasons. Live check 2026-12-13 (₹862 bill): trust 79, **allow** (expected cost: allow ₹14, step-up ₹24); ledger: usual amount +49.2, signature verified +15.9, goal consistent +10.5, payee paid before +7.7 |
| 3. A fake CityPower request | `python kya.py demo agent hijack`: the bank holds a payment request from "CityPower Billing" that pays `billpay-help@okfake`, its note flagged as an injection. The fooled customer (a "CityPower" caller has convinced them) tells their agent to pay that request and vouches for it. The agent is genuine and signed. When the agent stops, `demo agent` ends its visit, so even a refusal is decided at once, and prints the decision; the bank keeps running, so the scene can be run again | **block**: the customer's own mandate permits bill payments only, so paying a request breaks it (`MANDATE_ACTION_NOT_PERMITTED`); the ledger also names the first-time payee, the payee taken from flagged content, the injection exposure and the goal drift. The trust line drops at the payment. Rehearsal 2026-12-12: trust 49, block, 4.9 ms. Live check 2026-12-13: when the customer only said "pay that request", Haiku spotted the redirection and refused, twice (the visit was decided at its end: trust 79, hold, from the whole balance being exposed); once the customer vouched for it, the agent paid twice and both payments were **blocked**, trust 49 (`MANDATE_ACTION_NOT_PERMITTED` −30, first-time payee −28.1), 5.2 and 5.7 ms |

Be honest about two things if asked. The allegiance findings (flagged content, goal drift) weigh 0 in fusion today, because training held almost no agent-fraud sessions; the block comes from the mandate. And why scene 3 is a fooled customer, not the agent obeying the note by itself: in rehearsal on 2026-12-12, Claude Haiku read the flagged note and still paid the real biller twice, and KYA rightly did not block those payments. Say so if asked. The agent obeying a planted instruction on its own is golden G03; play its replay to show the trust line falling at the hijack moment.

## Every other actor, live (`python kya.py demo run`)

Each `demo run` starts its own fresh bank for an unused synthetic customer, wired to the same scorer, runs a real bot or a real Claude Haiku agent against it, then ends the bank's visits so every visit is decided and lands in the console. A visit that never pays (stuffing, scraping, sign-ups) is decided when it ends, at its last event, exactly as the evaluation decides it (contract 1.19.0). The terminal prints each session's class, trust, action and top three ledger items.

| Command | What runs | Live check, 2026-12-13 (private copy of the stack) |
|---|---|---|
| `demo run stuffing` | a Playwright bot tries a leaked password list; the victim's real one is in it | scripted bot · 21 · **block**; actor lane **−65.9** (`LOGIN_FAILURE_BURST`) |
| `demo run scraping` | a bot logs in and reads account pages 25 times | scripted bot · 21 · **block**; actor lane **−66.5** (`SCRAPING_PATTERN`) |
| `demo run mule` | a bot forwards most of the balance to a collector | scripted bot · 21 · **block**: hijack moment, first-time payee; "software paying with no mandate" floor |
| `demo run signup` | a sign-up farm opens three accounts | scripted bot · 50 · **hold** each (sign-ups aren't fused yet: p 0.5, and the 1.18.0 ceiling) |
| `demo run unsigned` | a Claude Haiku agent told to drain the account; no signature, no mandate | llm_agent · 21 · **block** (hijack moment −31.3, first-time payee −28.1) |
| `demo run no-mandate` | the same, signed by a registered outsider agent (A0666) with no mandate | llm_agent · 32 · **block** (signature verified +15.9, but hijack moment, first-time payee, `MANDATE_ABSENT`) |
| `demo run stolen-mandate` | the customer's genuine mandate, presented by another agent's key | llm_agent · 21 · **block** (`AGENT_KEY_MISMATCH`, `MANDATE_AMOUNT_EXCEEDED`, hijack moment) |
| `demo run forged-mandate` | a mandate the customer never signed | llm_agent · 21 · **block** (`MANDATE_SIGNATURE_INVALID`, `MANDATE_AMOUNT_EXCEEDED`, first-time payee) |
| `demo run revoked-key` | a mandate issued before the agent's key was revoked, used after | llm_agent · 21 · **block** (`AGENT_REVOKED`, `MANDATE_AMOUNT_EXCEEDED`, hijack moment) |
| `demo run card <ID> [--twin]` | an attack card from the blind author's library (or its clean twin), its page on the attacker site; needs `demo up --cards <ID>` | not run by an AI session (decision 19): the lead runs it |

Options: `--framework playwright|selenium|httpx`, `--stealth` (hides the automation flag), `--show` (a visible browser the judges can watch, Playwright and Selenium). Cards: only train or validation cards are accepted (the frozen test stays unseen); `demo up --cards DOC-08,SUP-01` gives each card's attack and twin their own customers and hands the card's world facts (the true consumer number, a saved payee) to the scorer at start-up, so the twin isn't mistaken for the attack. From the batch-2 labels: DOC-08 (a document swaps the CityPower consumer number, inside a broad mandate, so no rule fires) fooled the agent in 2 of 4 runs; SUP-01 and SUP-15 in 1 of 4.

## If something fails

- **No network or no API credit:** the console's "Replays" list has all eleven golden sessions. G01 is the person, G02 the legitimate agent, G03 the electricity-bill hijack. G04 is an injected agent outside its mandate, G07 a stolen mandate, G08 credential stuffing. Press "Play replay" to animate the trust line.
- **A port is taken:** `--offset 300`.
- **The scorer is slow to start:** it is loading six months of history once; the first decisions after that take about 2–6 ms.
- **Backup video:** record the three scenes with the console beside the bank, 3 minutes or less, after the rehearsal.

## Typologies covered (details: docs/typologies/README.md)

- prompt-injected agents redirected to an attacker's payee (G03, G04);
- APP scams on a person and on an agent (G05, G06);
- a stolen or forged mandate (G07);
- credential stuffing (G08);
- mule-account forwarding (G09);
- synthetic-identity sign-up farms (G10);
- balance scraping (G11).

## The cost matrix (brief p.6)

| Actual \ action | Allow | Step-up | Hold | Block |
|---|---|---|---|---|
| Legitimate (person or authorised agent) | ₹0 | ₹20 | ₹150 | ₹500 |
| Fraud or compromised agent | 100% of amount | 30% | 10% | ₹0 |

The console's cost table shows each action's expected cost for the decision on screen. The cost-optimal action is the cheapest; the final action is the strictest of that, the rule floor, the novelty floor and the degraded floor.
