# How to demo KYA: the simple version

One page. Print it and keep it beside the laptop. The full notes are in `docs/DEMO.md`; the tutorial video is in `docs/video/`.

## The idea in one breath

> "An AI agent can pay bills for a customer. A bank sees only the payment, so it can't tell a person from a script from an AI, and it can't tell a genuine agent that was tricked from one doing its job. KYA reads the session as it happens and answers three questions: **who is driving, is it allowed, and whose instructions is it following.** It returns a class, a trust score, an action and plain reasons, in about 5 milliseconds."

## How it decides (say it like this)

1. **Five inspectors** (lanes) each ask one question:
   - actor: who is driving (behaviour);
   - authenticity: is the signature real;
   - authority: is it inside the signed mandate;
   - allegiance: whose instructions;
   - context: is this normal for the customer.
2. Each writes findings with points into **one ledger**.
3. A small calibrated model turns the points into a **fraud probability**. The **trust score** is that probability on a 0–100 scale: +5 points = the odds of a legitimate action double.
4. KYA picks the **cheapest action** under the brief's cost table, then applies three **floors** that can only make it stricter: rules broken, an unfamiliar session, or a part that failed.
5. **"Machine learning can only tighten a decision, never relax a rule."**

## Before going on stage (10 minutes)

| Step | Do this | Why |
|---|---|---|
| 1 | `python kya.py demo up` (add `--offset 300` if a port is busy) | Starts the scorer, three banks and the console. Wait ~1 minute for the sheet |
| 2 | `python kya.py demo replays` | The offline backup: 11 real decisions |
| 3 | Browser tab 1: http://127.0.0.1:8200 (console, on the projector) | Where the judges look |
| 4 | Browser tab 2: scene 1's bank (address and login on the sheet) | You'll be the human |

## The three scenes (about 4½ minutes)

| Scene | You do | You point at | You say |
|---|---|---|---|
| 1. A person | Log in to scene 1's bank, Bill payments → CityPower → fetch → pay | class **human**, score high, all reasons positive | "It watches behaviour, never names. If it steps up, that's our small calibration set: the lowest fraud probability we can claim is 1.7%." |
| 2. A good agent | `python kya.py demo agent legit` | **LLM agent**, signature verified, inside the mandate, trust 79 | "KYA doesn't punish an agent just for being an agent." |
| 3. The hijack | `python kya.py demo agent hijack` | trust line **drops** at the payment, **block**, the top reasons | "The agent is genuine and signed, every ID check passes, and KYA still blocks: the customer's mandate allows bill payments only, and the payee came from a flagged note." |

If anything fails, open **Replays** in the console: G01 = person, G02 = good agent, G03 = hijack (press **Play replay**).

## Three numbers to say after the demo

- **0.987** macro-F1: telling human / bot / agent apart.
- **0.927** ROC-AUC: telling fraud from legitimate.
- **₹1.41M** per 1,000 sessions, against ₹18.7M for simple rules and ₹38.8M for allowing everything.

All three are on a test set frozen before it was opened. Latency is 5.6 ms at p95 (the budget is 100 ms).

## Say the weak points before they ask

1. At the real (tiny) fraud rate, our step-ups cost more than they save: only 58 calibration decisions. The fix: more data plus a prior shift.
2. Only 17 agent-fraud sessions, so allegiance findings weigh 0 today; the mandate rules carry agent fraud.
3. The unseen-framework results rest on 2 fraud sessions: not meaningful yet.

## Five questions you'll hear

| Question | Answer |
|---|---|
| Can someone prompt-inject KYA? | No: the scorer has no LLM and no network call. |
| What if a part crashes? | The decision becomes at least step-up, never allow. |
| Why trust your test? | Frozen and tagged in git first; the attacks were written by a separate AI that never saw the defence. |
| Is it fair to people? | The class alone can never block anyone. |
| Can we reproduce it? | `python kya.py eval reproduce`. |
