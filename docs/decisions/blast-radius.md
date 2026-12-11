# Blast radius (PLAN 3.17)

- **Status:** built 2026-12-11, under the lead's "build all of them one by one". The reading of "bound payees shrink it" (§2) is our choice (assumption B26): the lead can change it.
- **Design:** p.16 ("Blast radius").
- **Code:** `common/blast_radius.py` (`blast_radius`), used by the authority lane (`engine/lanes.py`, the `BROAD_MANDATE` reason) and by the issuer (`python kya.py mandate issue`, the "At risk" line in `describe()`), so both compute the same figure.

## 1. The figure

The most a hijacked agent could still move under a mandate before it expires: the smaller of
- the period cap over the calendar periods left (India time), and
- the per-payment cap × the daily count over the days left.

The usable window runs from the later of now and `valid_from` to the millisecond before `expires_at` (a payment at `expires_at` is already expired). At a decision, what the mandate's counters already hold (store item 6) comes off today's payments and this period's cap, so the figure shrinks as the mandate is used. At issuance nothing is spent.

Worked example: G03's broad bill mandate (₹10,000 a month, ₹5,000 a payment, 2 a day), decided with 78 days and 3 calendar months left: months 3 × ₹10,000 = ₹30,000; days 78 × 2 × ₹5,000 = ₹7,80,000. The reason reads "Broad mandate: up to ₹30,000 at risk if this agent is hijacked".

## 2. Bound payees (B26)

The design says only "bound payees shrink it". Our reading: a mandate that names its payees can only ever pay those payees, so a hijacker can move money but never to itself. The figure keeps both numbers:
- `movable_inr`: everything that could still move (shown at issuance: "could move before expiry, but only to the payees listed above");
- `at_risk_inr`: what could reach a payee the customer never named. That's ₹0 for a bound mandate and the whole movable amount for a broad one.

`BROAD_MANDATE` (risk, no floor) is cited only when something is at risk. It lowers trust without forcing an action: a broad mandate is a weakness, not a breach.

**Not counted as shrinking it** (the design doesn't ask for it): `step_up_above`. A payment above it needs the customer's confirmation, which a hijacked agent shouldn't be able to give, but the figure stays the design's.

## 3. Edge cases

- Expired: ₹0. Not yet valid: counted from `valid_from`, with nothing spent.
- An expiry after the year 3000 (the format sets no last date): dates are worked out by day arithmetic, not the operating system's clock, which refuses them on Windows. Past the year 9999 the window ends on the calendar's last day.
