# engine/: the scoring path

**Owner:** lead.
This is the only code that runs between receiving one session's log and returning a decision. It's a **pure library**: `score(log, state_view) -> decision`. The HTTP endpoint and the state store itself live in `service/` (`contracts/STATE_STORE.md`).
**Design refs:** p.9 (architecture), p.12–21 (lanes, fusion, decision), p.21–22 (latency, fail-safe).

## Layout

```
engine/
  io/              parse and validate the log; bound the input (pointer downsampling cap, last window for long logs + reason code)
  lanes/
    actor/         base and extended passive features, probe results, model A (base) and model B (base+extended),
                   conformal novelty, mixed-session change-point segments
    authenticity/  request-signature result, signing key vs mandate thumbprint, mandate signature, replay,
                   reputation (smoothed), behavioural continuity
    authority/     mandate compiler (rule functions cached by mandate_id), all checks with minimum actions,
                   period/day counters, blast radius
    allegiance/    payee origin, goal drift (Markov), hijack moment (change-point), injection exposure (reads stored flags),
                   susceptibility, agent-challenge reply checking
    context/       principal profile, payee assurance (name result, bill due, purpose fit, payee history),
                   no-name fallback, cross-session memory reads, campaign hot list
  ledger/          evidence items: code, lane, points (log-likelihood ratio), template, availability, cited event ids
  fusion/          logistic regression / EBM with monotone constraints + isotonic calibration → p_fraud
                   (loads trained artifacts from models/; never trains here)
  decision/        expected cost, strictest of four (cost, rule floor, novelty floor, degraded floor), trust score,
                   agent class + mixed rule, reason ranking, decision line, counterfactual
  runtime/         per-lane time budgets, degraded handling, audit log (input hash + versions), replay
  tests/
```

The state view the engine receives is defined in `common/state_store.py` (PLAN 2.6), because the service, training and evaluation all build the same store.

## Rules

- Each lane is a function: `(session, state_view, upstream) -> LaneResult` (evidence items + lane extras). `upstream` holds only documented inputs from earlier lanes; for example, allegiance gets the actor lane's probe and susceptibility results. Lanes never call each other directly.
- No LLM, no network, no per-request file loading. Models, rules and the catalogue load once at start-up.
- Missing extended fields produce evidence marked *unavailable*. They never count as a pass.
- Any exception or budget overrun in a lane marks it degraded, which forces at least `step_up`.
- Write-time work (injection scanning, name lookups, counter and reputation updates) belongs in `jobs/`. The engine only reads its results.
- **Never read `payment_outcome` events.** They are written after the decision, so reading one would be reading the future.
- **Decision maths comes from `common/decision_math.py`,** and every output must pass `decision_problems()`.
- The actor model's features never include `agent_id`, `agent_mandate` or `agent_identity`.
- Import only `common/` plus these libraries: numpy, scikit-learn, lightgbm, interpret, mapie, ruptures, datasketches, datasketch, the chosen rule engine and the crypto library.
- Every rule gets a unit test. The authority rules also get Hypothesis property tests. Decision maths is tested against the p.20 threshold table.
