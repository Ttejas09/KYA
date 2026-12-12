# The decision: a guide for people

This is what `POST /score` returns for one session (design p.12).

- **Machine-checkable versions:** [decision.schema.json](decision.schema.json) and [evidence.schema.json](evidence.schema.json)
- **Worked example:** [examples/decision.example.json](examples/decision.example.json)
- **Check a file:** `python kya.py validate --decision <file>`

## The brief's five fields (top level, with the brief's names)

| Field | Meaning |
|---|---|
| `agent_class` | `human`, `scripted_bot` or `llm_agent` |
| `agent_trust_score` | 0–100, higher is safer. It follows from the fraud probability (below). |
| `action` | `allow`, `step_up`, `hold` or `block` |
| `reason_codes` | At least 3 ranked plain-language reasons. Each is the sentence of one evidence item. |
| `scoring_latency_ms` | From receiving the request to the answer being ready, with network excluded |

Everything else is in `details`.

## Evidence: the scorer's unit of reasoning

Each lane writes **evidence items** into a ledger (design p.19). Every item has:

- **`code`:** a stable id from the catalogue, e.g. `MANDATE_AMOUNT_EXCEEDED`. Auditors look it up.
- **`lane`:** actor, authenticity, authority, allegiance or context, or `runtime` for system reasons.
- **`points`:** how hard it pushes, on the trust-score scale. **Negative pushes toward fraud, positive toward legitimate.** 5 points doubles or halves the odds.
- **`available`:** false if the needed input was missing. Then the item is worth exactly 0, because missing is never safe.
- **`text`** and **`event_ids`:** the plain-language sentence, and the events that prove it.
- **`min_action`:** only rule evidence (authority and authenticity) has one. It's the rule's floor, e.g. `block`.

## How the action is chosen: walking through the example

The example is an injected agent trying to pay **₹9,500** to `upi:billpay-help@okfake` under a bill mandate that allows **₹5,000** to one biller.

1. **The ledger** (ranked by size):
   - amount over the mandate limit: **−30**, floor block;
   - payee not in the mandate: **−25**, floor block;
   - payee first appeared in a flagged payment-request note 28 s earlier: **−22**;
   - agent signature verified: **+6**;
   - name check unavailable: **0** (unavailable).
2. **Fusion** turns the evidence into a calibrated fraud probability: `p_fraud = 0.955`.
3. **Expected cost of each action** at A = ₹9,500 (brief's matrix):

   | allow | step-up | hold | block |
   |---|---|---|---|
   | ₹9,072.50 | ₹2,722.65 | ₹914.00 | **₹22.50** |

   So the cheapest action is **block**.
4. **The four candidates:**
   - cost-optimal **block**;
   - rule floor **block**;
   - novelty floor none;
   - degraded floor none.

   The final action is **the strictest: block**.
5. **Trust score** = 50 + 5·log2(0.045 / 0.955) ≈ **28**.
6. **Reasons:** the three largest ledger items. Plus a **decision line** (why this action) and a **counterfactual** (what would change it).

## Points vs the score

Points show how strongly each piece of evidence pushed **before calibration**. Calibration then turns the total into an honest probability: "0.955" really means about 95.5% of such sessions are fraud. So the score isn't simply 50 plus the sum of the points. The points tell you *why* and *how much relative to each other*; `p_fraud` and the score tell you *how likely*.

## Rules every decision obeys

`decision_problems()` checks all of these on every decision. Each rule has a test in `common/tests/test_decision_contract.py`.

1. **The trust score follows from `p_fraud`** by the design's formula.
2. **The expected costs follow from the brief's cost matrix**, and `cost_optimal` really is the cheapest, except that a sign-up's (`exposure_basis: signup_default`) stops at `hold` (1.18.0). A sign-up moves no money, and fusion can't score sign-ups yet, so the cost matrix alone would block every genuine new customer. Rule floors are untouched.
3. **The final action is the strictest of the four candidates**, so a model can never relax a rule.
4. **The rule floor is the strictest `min_action` in the ledger**, and only authority or authenticity evidence may set one. `hard_floor` is the same value.
5. **Anything degraded forces at least a step-up**, and a degraded lane has no score. A component that isn't built yet (for example `novelty`, until PLAN 3.3) is listed as degraded too: unknown is never safe.
6. **The ledger is ranked by size**, the lane scores are sums of their evidence, and unavailable evidence is worth 0.
7. **Every reason shown is the ledger's own sentence** for a code in the ledger, with at least 3 reasons. An allow decision lists supporting evidence, never risks.
8. **Classes:** probabilities add up to 1, and mixed sessions follow the design p.6 rule.
9. **An agent challenge** only comes with a step-up and the reason `AGENT_CHALLENGE_ISSUED`.
10. **Every sentence comes from the reason-code catalogue** ([reason_codes.toml](reason_codes.toml)):
    - each evidence item uses its code's lane and rule floor;
    - it pushes the score the way the code's direction says. A *risk* can never add points, which is the design's monotone constraint (p.19);
    - its text is exactly the template filled with its params;
    - the decision line and the counterfactual are catalogue sentences too.

**A note on the design's own sample** (p.12): it pairs `p_fraud` 0.93 with score 28, but the formula gives **31**. Our contract would reject that output, so our example uses 0.955, which really does give 28. A test documents this.
