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

Still to write: `assumptions.md` (design assumptions 1–11), `licences.md` (PLAN 0.11), and one file for each builder choice as it gets decided.
