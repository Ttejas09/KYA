# The synthetic world: customers, their history and rupee anchors (PLAN 1.12)

**Status:** decided 2026-12-11. The lead approved the plan ("otherwise its a go"), asked that histories cover every kind of payment rather than mostly UPI, and then said "do as you see optimal and fast"; the choices below are the recommendations they were shown.
**Design:** p.18 (principal profile, payee assurance), p.25 (principals seeded from PaySim, the agent registry). **Assumptions:** B12, B19, B20, B21.

## What we built

`python kya.py world write` makes, from one seed, the world the runs start in on 1 Nov 2026 (`data/state/world/`, git-ignored, byte-identical on every laptop; `simulation/tests/test_world.py` pins its SHA-256):

| File | What | State store item |
|---|---|---|
| `customers.json` | 300 customers C1001–C1300: names, account and UPI id at our bank, device keys (public halves), usual payees with the time each was saved, billers with consumer numbers and due days, regular shops, agents, habits | 1, 3 |
| `payees.json` | the people, shops and billers they pay | 4, 7 |
| `history.jsonl` | every session from 1 May to 31 Dec 2026, in time order (from 1 Nov, the background around the runs; changed in 2.1) | replayed for 2 |
| `profiles.json` | each customer's profile as of 1 Nov 2026 (`profile_of`) | 2 |
| `manifest.json` | the seed, counts and each file's SHA-256 | |

The registry gains a **fleet** of 24 agents, A0101–A0124: 3 synthetic operators × every framework and model we run (browser-use and playwright-mcp-loop on qwen3:8b, llama3.1:8b and qwen3:4b; midscene on qwen3-vl:8b and qwen3-vl:4b). They're registered 11 days apart from 12 Jan 2026. A0105 is revoked during the history (14 Aug); A0113 (12 Nov) and A0120 (21 Nov) are revoked during the runs, so `AGENT_REVOKED` cases exist. Each customer uses 1–3 fleet agents, so one agent serves many customers, as a real operator's does, and its reputation and behaviour build up across them (items 9 and 10). The true model is on the roster entry, never on the card.

## Decisions

1. **Every kind of payment, each on its own official average** (the lead: "Dont you think the project is focusing on upi payment too much and ignoring other payments?"). The kinds are the ones our bank offers:

   | Kind | PaySim shape | Official FY2024-25 average | Source |
   |---|---|---|---|
   | UPI, person to person (incl. payment requests) | TRANSFER | ₹2,710 | RBI Payment System Indicators (Apr–Jan) × PIB 2106794 share; value less PIB 2114335 |
   | UPI, person to merchant | PAYMENT | ₹628 | same |
   | IMPS | TRANSFER | ₹12,692 | RBI Payment System Indicators, FY2024-25, row 2.3 |
   | NEFT | TRANSFER | ₹46,115 | RBI Payment System Indicators, FY2024-25, row 2.5 |
   | BBPS bills | PAYMENT | ₹3,990 | NPCI Retail Payments Statistics, FY2024-25, row 8 |

   Each average is value ÷ count, recomputed in code (`rupee_average()` in `simulation/principals/rupees.py`) from the figures quoted there, and pinned by a test. The UPI split exists only for April 2024 to January 2025 (B19).
2. **Match the mean, of the draws themselves.** The official figure is a mean, so each kind is scaled until its mean equals it. A draw reads PaySim's percentile table by straight lines, and that rule's mean isn't PaySim's: the top 1% of transfers (10,000,000 up to 92,445,516.64) lifts the drawn TRANSFER mean to 1,280,666 against the data's 906,229. Scaling by the data's mean would overshoot every transfer average by 41%. So `scale()` divides by `drawn_mean()`, and the expected draw equals the official average exactly (tested).
3. **How often each kind is used:** India's FY2024-25 counts for the kinds a customer chooses freely (UPI person 34.8%, merchant 57.6%, NEFT 4.8%, IMPS 2.8%), varied per customer. UPI is 92% of the count, as in India; by value NEFT carries 56% of the money (IMPS 9%), so big-ticket payments naturally go over account + IFSC.
4. **Bills are a calendar, not a share.** Each customer has their billers (CityPower for 92%), pays each one monthly 0–6 days before its due day, about their usual bill. National BBPS volume (1.2% of the count) would give most customers no bill history, and the bill-hijack showpiece (G03) needs "bill due" context.
5. **Payees are shared like PaySim's receivers.** Each person gets a number of payers drawn from PaySim's senders-per-receiver shape and is dealt out to that many customers, so a payee paid by many strangers (a mule) stands out against a realistic background (design p.18). A third are accounts (IFSC KYAB0 or FAKE0), the rest UPI ids; 15% carry role words (rent, tuition, cook), so honest payees look like the attack cards' ids too (PLAN 2.5 note). People paid once (10% of UPI person payments) are ordinary synthetic people too: nothing in an id says how it came to be paid.
6. **Generated, not committed:** about 18 MB, rebuilt in about 3 seconds; the hash pin makes any change visible.

## What came out

From `python kya.py world write` (digest `694b0beb…`), read back from the files:

| Kind | Payments | Share | Mean | Official | Median |
|---|---|---|---|---|---|
| UPI, person to person | 14,619 | 33.0% | ₹2,629 | ₹2,710 | ₹864 |
| UPI, person to merchant | 22,412 | 50.6% | ₹617 | ₹628 | ₹347 |
| IMPS | 1,005 | 2.3% | ₹11,614 | ₹12,692 | ₹4,131 |
| NEFT | 1,606 | 3.6% | ₹40,840 | ₹46,115 | ₹13,800 |
| BBPS bills | 4,620 | 10.4% | ₹4,241 | ₹3,990 | ₹2,089 |

- **The mix of payments by choice** (bills aside): UPI person 36.9%, merchant 56.5%, NEFT 4.1%, IMPS 2.5%, against India's 34.8%, 57.6%, 4.8%, 2.8%. A transfer goes by UPI when the customer has no saved account yet, which moves a little from IMPS and NEFT to UPI.
- **Payees shared like PaySim's receivers:** of the 957 usual payees paid in the history, 49.5% have 1 payer, 22.7% 2, 11.8% 3, 7.1% 4 (PaySim: 50.1%, 20.9%, 11.2%, 6.7%). Another 1,584 people are each paid once.
- **Sessions:** 62,105 (44,262 payments; 17,843 balance checks; 8,177 by an agent). 36 customers change phone, 20 keep two devices; 113 customers use one agent, 118 two, 69 three; 27 take-ups fall in the runs' first month.

## Known limits

- **Realised means wobble around the anchors.** Six months of 300 customers is a few thousand draws per transfer kind from a heavy tail, so the realised mean differs from the official one (table above) while the expected value is exact.
- **No per-rail transaction limits:** the bank has none yet, and the largest draws are larger than real rails allow (the biggest UPI person payment is ₹6,69,011).
- **We haven't compared the small-payment share with an official ticket-size table.** RBI's Payment System Report gives UPI counts by ticket size; worth a check before the dataset card (2.15).
- **No money comes in** (salaries, refunds), so balances aren't simulated. 2.1 decided them (B22): three months of the customer's average spending in hand on 1 Nov, plus their background spending to 31 Dec.
- **Bills don't follow the seasons;** each customer's usual bill is one draw, varied ±15% a month.
- **History sessions record a device number,** not the hashed device id the bank logs; 2.6 maps them.
- **Attacker accounts and the mule watchlist** come from the attack cards, which only code may read: 2.1 adds them at run time, and makes the mule accounts (C1301 onwards) in the plan (`decisions/orchestrator.md`).

## Changed in 2.1 (2026-12-11)

- **Customers keep living through the runs window** (`d643d08`): their ordinary sessions continue as background from 1 Nov to 31 Dec 2026, December bills included, so the orchestrator's runs fall between them and a run is never a customer's first activity in weeks. 82,151 sessions, 58,715 payments in all. `profiles.json` is still as of 1 Nov.
- **Aakash Gas consumer numbers have 8 digits** (`0ce547f`), as the attack brief says; `tests/test_world_matches_attack_brief.py` keeps the two in step.
- Both changed the world's digest, which `simulation/tests/test_world.py` pins.

## What the independent review found (all fixed, each with a test)

1. **A profile counted the session being decided:** it kept sessions that had *started* before its moment. Sessions now carry an end time, and `profile_of` reads only sessions that *ended* before it.
2. **One-off payees' ids gave away their payer:** they were numbered from the customer's id. People are now numbered 1, 2, 3 … in the order they're made.
3. **Agents were taken up after their revocation** (10 of A0105's adopters), and two customers held only a revoked agent. Take-ups now stop a day before revocation, and everyone keeps one agent usable when the runs start.
4. **`new_payee` was wrong at the start:** the first payment in May to a payee saved years earlier was "new". The bank's memory now starts with the payees, billers and regular shops known before 1 May.
5. **The files carried the generator's plan:** each person's planned number of payers, which is the mule signal the payee lane must find for itself, is no longer written. The customers' settings sit under `habits`, and `world_files.py` says what 2.6 may seed.
6. **Impossible times:** device keys before the account opened; payees saved before their own account opened. Both now follow the accounts.
7. **A second device kept was never used again** once added; both are now used.
8. **Amounts:** monthly bill variation averaged 1.1% high (now mean exactly 1), and the 300 spending levels averaged 0.948 (now averaged to exactly 1).
9. **Building the history changed the world it was given;** it now returns the one-off people separately, and building twice gives the same answer.

## Tests

`simulation/tests/test_world.py`: the averages from the quoted figures; the drawn mean equals the official average; a draw reads the table by straight lines; the pinned world digest; customers' names fit `CUSTOMER_NAME`; every payee id normalised and synthetic; nothing in a person says how or by whom they're paid; agents taken up only while registered; payees saved only once both accounts exist; a customer with two devices uses both; building the history leaves the world unchanged; nothing in the history happens before it could (agent registration, take-up and revocation; device added and revoked; payee saved); `new_payee` marks exactly each first payment; usual payees' sharing within 5 points of PaySim's; every kind and action occurs; a profile reads only sessions that ended before its moment (never its own); the saved profiles are `profile_of` at 1 Nov; the fleet covers every setup and hides the model from the bank; `world write` then `check`, and a changed file is caught.
