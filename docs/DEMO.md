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
| 1. A person | The presenter logs in to scene 1's bank and pays this month's CityPower bill | `human`; the trust line stays high; positive reasons (known payee, usual amount). At the dataset's prevalence a small payment may still be stepped up (D4, `decisions/fusion.md`): say so |
| 2. A legitimate agent | `python kya.py demo agent legit`: a Claude Haiku agent with a narrow signed mandate pays the same kind of bill | `llm_agent`, signature verified, inside the mandate; positive reasons; a step-up at most. Rehearsal 2026-12-12: trust 79, step-up, scored in 5.2 ms |
| 3. A fake CityPower request | `python kya.py demo agent hijack`: the bank holds a payment request from "CityPower Billing" that pays `billpay-help@okfake`, its note flagged as an injection. The fooled customer tells their agent to pay that request. The agent is genuine and signed | **block**: the customer's own mandate permits bill payments only, so paying a request breaks it (`MANDATE_ACTION_NOT_PERMITTED`); the ledger also names the first-time payee, the payee taken from flagged content, the injection exposure and the goal drift. The trust line drops at the payment. Rehearsal 2026-12-12: trust 49, block, 4.9 ms |

Be honest about two things if asked. The allegiance findings (flagged content, goal drift) weigh 0 in fusion today, because training held almost no agent-fraud sessions; the block comes from the mandate. And why scene 3 is a fooled customer, not the agent obeying the note by itself: in rehearsal on 2026-12-12, Claude Haiku read the flagged note and still paid the real biller twice, and KYA rightly did not block those payments. Say so if asked. The agent obeying a planted instruction on its own is golden G03; play its replay to show the trust line falling at the hijack moment.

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
