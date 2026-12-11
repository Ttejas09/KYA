# The authenticity lane's checks (PLAN 2.11)

**Status:** decided by the lead on 2026-12-12 ("go" on the recommended options). Design p.14 (the table), p.15 (authority's "agent acting with no mandate"), p.14 fairness guardrails.

## What was already built

The interim lane (`decisions/scorer-before-training.md`) turned the gateway's verdicts into block codes (`AGENT_SIGNATURE_INVALID`, `AGENT_KEY_UNKNOWN`, `AGENT_REVOKED`, `AGENT_SIGNATURE_STALE`, `AGENT_SIGNATURE_REPLAYED`) and blocked a genuine mandate bound to another agent's key (`AGENT_KEY_MISMATCH`). The mandate's own signature (row 3) is checked in the authority lane (`MANDATE_SIGNATURE_INVALID`, block) with the session's own customer's keys.

## What 2.11 adds

1. **An unsigned agent paying with no mandate gets a step-up** (`MANDATE_ABSENT`; p.14 last row, p.15 first row). The bank's gateway logs a signature check only for a request that is signed or carries a mandate (`decisions/gateway-signatures.md`), so an agent in the customer's own browser leaves none. Only its behaviour shows it is there. The authority lane therefore reads the actor lane's class (`Session.actor_class`, set in `engine/score.py` once model A has answered). **Both automated classes count** (`llm_agent` and `scripted_bot`; the lead's choice): a mandate is the customer's delegation to any software. The floor is a step-up, so the class alone never blocks (fairness, p.14). A degraded actor lane sets no class; the degraded floor already forces a step-up.
2. **A genuine mandate on an unsigned request is a stolen mandate** (p.14 row 2: no key signed, so not the key the mandate names): `AGENT_KEY_MISMATCH`, block. This reverses the known limit recorded on 2026-12-11 ("left as is"); the lead took it in this step, where its row belongs. A forged mandate presented this way is already the authority lane's block.
3. **The registry is checked again at the decision moment** (PLAN 2.11, from 1.8). The gateway checked the key against the bank's copy of the registry when the request arrived. The scorer re-reads the card from its own store as of T (item 5, `registry_problem` in `engine/lanes.py`): a key the store doesn't know as this agent's, or no longer lists on the card, is `AGENT_KEY_UNKNOWN`; a card revoked before T is `AGENT_REVOKED`. A revocation at or after T never shows (the store's point-in-time rule).
4. **The race left open in 1.9 is closed without a contract field** (the lead's choice). The visit's **worst** check speaks for its payment (`payment_check`): failed before unsigned before verified, the latest of equals. Everything in a visit shares its cookie, so a forged, stale or replayed request, or unsigned software holding a stolen mandate, could have sent the payment behind a genuine request's check. When every check verified, **each** one is re-checked in the registry and must be the key the mandate names, so a second agent (or a revoked one) signing in the same visit blocks too. No recorded visit mixes verdicts or keys, so this costs no genuine agent anything.
5. **A check the gateway never writes counts as a malformed signature** (`check_of`): no details, no or an unknown verdict, verified with no key, a failure reason the gateway doesn't use. Checks are read once, into a `Check`, so no lane indexes raw event fields. And if the authenticity lane itself breaks on a visit with a signed request or a mandate, the decision gets `AGENT_SIGNATURE_INVALID` (block), as the authority lane already does with `MANDATE_MALFORMED`: a check that can't be carried out never verifies.

**Not in this step (the lead's choice):** reputation counts and behavioural continuity stay in PLAN 3.16. The lane already reads item 9 when it holds counts; nothing writes it outside the goldens yet.

## Builder details

- **`AGENT_UNSIGNED` is still cited on every unsigned visit.** Limiting it to visits where an agent drives left 13 recorded human visits with no payment below the 3-reason minimum (the scorer refuses those). It is info (0 points), so it never moves a score. Its sentence now reads true for a person, and for an agent visit with one unsigned request among signed ones (catalogue 1.2.0): "Not every request was signed by an agent, so no agent identity is verified".
- **`AGENT_KEY_MISMATCH`'s sentence** now covers both cases: "The request was not signed by the key the mandate names (a stolen mandate)".
- **Golden G06** (contract 1.16.0) no longer carries an `absent` signature check the real bank never writes; its `MANDATE_ABSENT` now comes from model A alone, as its `why` always said ("a measured rate, not a guarantee").

## On the recorded data (train + validation, 378 real visits, no labels read by the scorer)

| | visits | new floor |
|---|---|---|
| Human payments | 55 | none |
| Unsigned AI-agent payments, no mandate | 36 | step-up (`MANDATE_ABSENT`) |
| Bot payments, no mandate | 35 | step-up (`MANDATE_ABSENT`) |
| Signed agent visits (27 with a payment) | 43 | unchanged (the registry re-check found nothing new) |
| Unsigned requests carrying a mandate | 0 | — |
| Visits mixing signature verdicts | 0 | — |

Every visit scored (fewest reasons: 3). While fusion is not built, every decision is at least a step-up anyway (the degraded floor), so these floors show in `hard_floor`, not yet in the action.

## Tests

`engine/tests/test_authenticity.py`: every pair of signature verdicts on golden G02's two requests (or none) × mandate kept, removed, rebound or forged × actor class (or degraded), 1,040 cases scored, each with exactly the table's floor, and every authenticity floor in the catalogue reached; the class alone never sets more than a step-up; the registry re-check (a revocation before T blocks, one after T never shows, unknown and retired keys, a second agent's or a revoked agent's check in the same visit); six kinds of check the gateway never writes; the lane breaking; an actor lane over budget lending no class. Seven deliberate breaks of the rules (each in memory) were each caught.

## The independent review (2026-12-12)

A subagent given the code, the design pages and the invariants, not these conclusions, found no point-in-time leak and no genuine agent wrongly blocked, and:

1. **The race fix covered only failed checks** (risk): unsigned software with a stolen mandate, a second agent's own key, or a revoked agent could still sit behind the owner's verified check. Fixed: the worst check speaks, and every verified check is held to the registry and the mandate (item 4 above).
2. **A check with no details raised outside every lane** (bug, crafted logs only): the service answered 503 and the bank stepped up a payment the mandate blocks. Fixed: `check_of` (item 5).
3. **The authenticity lane had no guard** (risk, crafted logs only): a crash degraded a block to a step-up. Fixed: the `AGENT_SIGNATURE_INVALID` guard.
4. **`failed` with reason `absent` set no floor** (nit; the schema forbids it). Fixed: `absent` is a verdict, not a failure reason.
5. **The class-only `MANDATE_ABSENT` carries −12 points** (risk for fusion). Not changed here: at 0 points the floor's own reason would rank last and could drop out of the five shown. Written into PLAN 2.12 instead: fusion must use the actor class once, and a test must show the class alone can't make a block the cheapest action.
6. **`AGENT_UNSIGNED`'s new sentence was false** on a visit with one unsigned request among signed ones (nit). Reworded within 1.16.0, which had not left this machine.

## Latency (`python kya.py latency`, i7-13620H, 556 visits × 50)

Two runs: p50 1.79 / 1.71 ms, p95 5.08 / 5.07 ms, p99 6.59 / 6.56 ms, max **97.1** / 33.6 ms. The 97 ms was one decision in 27,800 and did not repeat; `results/latency/latency.json` holds the second run. After 2.8: p95 4.44 ms, max 8.65 ms. The "mandate rules and signature check" row is 1.7 ms at p95 against "under 1 ms" (1.5 ms after 2.8); the registry re-check of every verified check adds a little to it. The scorer stays well inside p95 ≤ 30 ms; a single near-100 ms outlier is worth watching on the demo laptop.

## Known limits

- The "no mandate" floor for an unsigned agent is only as good as model A: on frameworks it never saw, recall ranges from 0.02 (browser-use) to 0.96 (`decisions/actor-model-a.md`). The novelty floor (conformal score, not built) is what catches an unseen framework.
- Until mixed-session segments exist (change-point, 3.x), the class is the whole visit's: a person who hands over to an agent mid-visit is classed as one or the other.
- A failed check anywhere in the visit blocks its later payments, and an unsigned one blocks a mandate's, even when the payment's own request verified. That is deliberate (fail safe); a deployment where genuine agents often retry after a clock error, or send some requests unsigned, would see it as false positives.
