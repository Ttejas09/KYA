# Decisions

One short file per decision. Covers the design's open questions (p.31), the builder choices (p.32), and anything an agent raises as infeasible or unclear.

Template:

```
# <decision title>
- Date:
- Design ref: p.N
- Question:
- Options considered:
- Decision:
- Why:
```

Decided so far:
- [exposure-values.md](exposure-values.md): exposure for sign-up, add-payee and login-only sessions
- [fraud-prevalence.md](fraud-prevalence.md): the real-world fraud rate used for re-weighting
- [agents-bots-and-models.md](agents-bots-and-models.md): bots, AI agents, models, the held-out framework, and a ₹0 budget
- [state-store.md](state-store.md): in-memory store with a write journal, owned by `service/` (not Redis)
- [assumptions.md](assumptions.md): **every assumption**. The design's eleven, the eighteen we added, and the status of the open questions and builder choices, each pointing to the file or test that enforces it.

- [bank-framework.md](bank-framework.md): the mock bank uses FastAPI + Jinja2 + plain JS, with telemetry injected from one template block
- [signatures-and-keys.md](signatures-and-keys.md): the `cryptography` library for Ed25519, our own RFC 9421 code, and synthetic test keys derived from a public label
- [payee-identifiers.md](payee-identifiers.md): one spelling per payee id; IFSC in upper case, checked against the RBI format
- [mandate-header.md](mandate-header.md): an agent presents its mandate in the `KYA-Mandate` request header; the bank attaches it to the payment untouched (PLAN 1.7)
- [agent-registry.md](agent-registry.md): the agent registry in `common/`, read as of a moment; mandates only for registered, active agents; agents' keys and rotation (PLAN 1.8)
- [gateway-signatures.md](gateway-signatures.md): which requests the gateway checks, our Web Bot Auth policy (nonce required, 5-minute window, query, body and mandate covered), the order of failure reasons, and that it logs but never rejects (PLAN 1.9)
- [bank-ui.md](bank-ui.md): the bank front-end brief's open decisions, and the design freeze on 2026-12-10
- [attack-authorship.md](attack-authorship.md): a blind, locked Claude session wrote the attack library (PLAN 1.10/2.5 had no free teammate); the lock and its tests, the brief, clean twins, the sealed test-only styles and their SHA-256, honest limits
- [attacker-site.md](attacker-site.md): the attacker site (PLAN 1.10), built by the defence side but never told which page is the attack; random addresses, identical headers, a hidden control door; the bank fills forms from links, refuses forms from other sites, and takes support-chat scripts
- [synthetic-world.md](synthetic-world.md): the synthetic world (PLAN 1.12): 300 customers with six months of history across every kind of payment, each anchored on its official Indian average (UPI, IMPS, NEFT, BBPS); payees shared like PaySim's receivers; a fleet of 24 agents across every framework and model, 3 revoked part-way
- [rule-baseline.md](rule-baseline.md): the rule-based baseline (PLAN 1.11), frozen before any data: block on a mandate amount, payee or category breach; step up on an automation flag or a new payee above ₹10,000 (RBI discussion paper, April 2026); a mandate check it can't carry out counts as broken
- [dataset-v1.md](dataset-v1.md): the dataset (PLAN 2.15): 30 broken sessions dropped by rules fixed before any model, runs split by the plan's window and volunteers by customer group, the split in each label and in `data/splits/`, and the fitted generator pulled forward to reach the brief's 1,000
- [authenticity-lane.md](authenticity-lane.md): the authenticity lane's table (PLAN 2.11): an unsigned agent with no mandate gets a step-up from the actor lane's class; a genuine mandate on an unsigned request blocks; the registry re-checked as of the decision; any failed signature check in a visit speaks for its payments
- [fusion.md](fusion.md): fusion v1 (PLAN 2.12): the ledger becomes p_fraud by a sign-bounded logistic regression over replayed train sessions, isotonic on validation, within 1/(n+2); the actor class never an input; the two p.24 bot signals; the time-ordered replay
- [actor-extended-features.md](actor-extended-features.md): the actor lane's extended features (PLAN 3.1): pointer rate & teleport clicks, continuous-stroke kinematics & Fitts speed, per-field no-keystroke vs autofill shares, load-scoped scroll visibility, and the pointer-only grid-click probe reserved for Gate 3
- [agent-challenge.md](agent-challenge.md): structured payee-source agent challenge (PLAN 3.10): HTTP header/endpoint transport preserving the frozen bank UI, egress proxy responder provenance rules, two-call state-store & ledger consistency, and keeping fusion-1.0.0 weights untouched until PLAN 3.18
- [hard-mode-and-probes.md](hard-mode-and-probes.md): hard-mode mimicry 0–3 for bots & planner (PLAN 4.1, level 3 test-only) and Option A UI-freeze-gated active probes (`bank/probes/`, `engine/` info findings & `probe_features`, PLAN 4.2)
- [licences.md](licences.md): every reused standard, model, tool, library and dataset, with its verified licence and any obligations, plus every citation checked against its source.

Still to write: one file for each remaining builder choice as it gets decided.
