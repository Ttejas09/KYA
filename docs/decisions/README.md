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
- [assumptions.md](assumptions.md): **every assumption**. The design's eleven, the sixteen we added, and the status of the open questions and builder choices, each pointing to the file or test that enforces it.

- [bank-framework.md](bank-framework.md): the mock bank uses FastAPI + Jinja2 + plain JS, with telemetry injected from one template block
- [signatures-and-keys.md](signatures-and-keys.md): the `cryptography` library for Ed25519, our own RFC 9421 code, and synthetic test keys derived from a public label
- [payee-identifiers.md](payee-identifiers.md): one spelling per payee id; IFSC in upper case, checked against the RBI format
- [licences.md](licences.md): every reused standard, model, tool, library and dataset, with its verified licence and any obligations, plus every citation checked against its source.

Still to write: one file for each remaining builder choice as it gets decided.
