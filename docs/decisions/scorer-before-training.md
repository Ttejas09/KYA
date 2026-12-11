# The scorer before its models are trained

- **Date:** 2026-12-11.
- **Decided by:** the lead. They asked to build every part of the scorer that needs no session data, as fast as possible, and agreed that what isn't built yet is reported as **not built**, never faked.
- **Design refs:** p.9 (the scoring path), p.12–21 (lanes, ledger, fusion, decision), p.21–22 (latency, fail safe).
- **Code:** `engine/` (`lanes.py`, `evidence.py`, `score.py`), `service/app.py` (`python kya.py service`). Commits `31898af`, `454873e`.

## What is built

| Part | State |
|---|---|
| authority lane (mandate signature, principal, validity, action, currency, amount, payee, category, step-up threshold, broad mandate) | built |
| authenticity lane (the gateway's signature result, key and agent match, revocation date, reputation when the state has it) | built |
| allegiance lane (payee from the mandate, saved or paid before, biller, flagged or unscanned content naming the payee, outside links, pasting after an outside page, typing) | built, except goal drift and the hijack moment (trained Markov and change-point models) |
| context lane (device, payee memory, pass-through, first-time payee, amount against the customer's usual, name check, bill due, purpose fit) | built |
| evidence ledger, reasons, decision line, counterfactual, expected costs, the four floors, trust score | built; every decision passes `decision_problems()` |
| `POST /score`, wired to the bank (`KYA_SCORER_URL`) | built |
| actor lane (two LightGBM models, probes, novelty, segments) | **not built**: needs recorded sessions (PLAN 2.7) |
| fusion and calibration | **not built**: needs labelled sessions (PLAN 2.8) |
| period and day counters of the mandate | **not built**: the store exists now; the counters are PLAN 2.9 |
| the point-in-time state store and `POST /observe` | **built 2026-12-11** (PLAN 2.6, `decisions/engine-runtime.md`) |

## How "not built" shows in every decision

- `details.degraded` lists `actor` and `fusion`, and the ledger carries `SCORING_DEGRADED`. By the decision contract, a degraded fusion means `p_fraud = 0.5` (trust score 50), and the degraded floor makes the action **at least step-up**. Nothing is ever allowed yet.
- The novelty floor is step-up: with no training data, every session is unlike it.
- `agent_class` is `human` with equal class probabilities (the contract's tie rule), and `versions.models` says `not built`.
- **The consequence to know before a demo:** at p = 0.5 the cost-optimal action is hold above about ₹650 and block above about ₹3,500. So legitimate payments (G01, G02) are held or blocked until fusion is trained. The rule floors are already exact: G04 (outside the mandate) and G07 (stolen mandate) block for the mandate's and identity's own reasons.
- Bot-only visits with no payment (G08, G11) need actor-lane reasons, so the engine refuses to decide on fewer than 3 (invariant 5). The service answers 503, and the bank fails safe to step-up.

## The interim state

> **Superseded 2026-12-11** by the state store (`decisions/engine-runtime.md`): the service now seeds a point-in-time store and asks it for a view as of each decision, so sessions from 1 Nov onwards no longer need the 409, and November and December payments are replayed in time order. Kept below as the record of what ran before.

Until the store exists, `service/app.py` builds one state at start-up from `data/state/world/` as of the profiles' date (**1 Nov 2026**): device keys live then, saved payees, payees paid before then (from the history), registered billers, median amounts per kind, and when each account opened (so a payee's age is computed as of the session).

- **Point in time (invariant 8):** a session decided at or before that date is refused with 409, because the snapshot would show it its own future.
- **Unavailable, never safe (invariant 3):** the bank's hashed device ids, cross-session memory (payers per payee, sign-ups per device) and agent incidents are left out, so no evidence is drawn from them.
- **Known staleness:** payments made by the world's customers in November and December are not in the snapshot, so a payee first paid then can look first-time. The store of PLAN 2.6 replays them in time order.
- Customers outside the world (the goldens' `C0101`…, the bank's own `seed.json`) are unknown: no device key, so any mandate they sign fails `MANDATE_SIGNATURE_INVALID` (block).

## Measured

On the lead's laptop, one recorded mule-forwarding visit scored 200 times in-process: **p50 0.13 ms, p95 0.18 ms** (target p95 ≤ 30 ms). The live check ran the bank against the service: the bot's ₹48,000 forward was blocked and declined.

## Builder choice proposed

Mandate rules are plain Python, not Cedar (PLAN 2.9 leaves the choice open): the per-payment checks are a dozen comparisons on a signed JSON object, each tested on the goldens, and Cedar would add a dependency and a translation step for no extra check. **Kept by the lead** (2026-12-11).

## After the independent review (2026-12-11)

- **A mandate check that can't be carried out counts as broken**, as in the baseline (1.11): if the authority lane fails on a payment carrying a mandate, the ledger gets `MANDATE_MALFORMED` (block), so a crafted mandate can't crash its way down to step-up.
- **Support only from a genuine mandate:** `PAYEE_FROM_MANDATE`, the key check and the counterfactual read the mandate only if this customer's own device key signed it.
- **`MANDATE_WITHIN_SCOPE` is not claimed** while a mandate has period or daily limits, because those counters need the store (2.6); nor beside any other authority finding.
- **The 409 gate uses the session's earliest event,** so a late event can't lift an older payment past the snapshot.
- **The counterfactual says nothing** when another rule would still block.
- **Outside-link prefill** is matched in the bank's own spelling (a bare account number or UPI id).
- **Known limit, left as is by the lead** ("no need to think that deep for a prototype"): a genuine mandate presented on an *unsigned* request (gateway `absent`) gets no rule floor: `AGENT_UNSIGNED` is info.
