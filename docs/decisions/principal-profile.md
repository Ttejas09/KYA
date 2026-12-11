# Principal profile features (PLAN 3.12)

- **Status:** built 2026-12-11, under the lead's "build all of them one by one". The two thresholds in §1 are our choice, fixed before any recorded data was looked at; the lead can change them.
- **Design:** p.18 ("Principal profile").
- **Code:** `engine/lanes.py` (`context`, `unusual_hour`), `common/state_items.py` (`session_hours`, `agents_used`).

PLAN 3.12 lists five features. Three were built with the scoring core (amount against the category norm, first-time payee, new device). This step adds the other two.

## 1. Unusual hour (`UNUSUAL_HOUR`, risk)

A payment's India-time hour is unusual for a customer with **at least 20 past sessions** when that hour, with one hour either side, holds **under 2%** of those sessions (fewer than 1 in 50).
- **Why one hour either side:** a customer who usually logs in at 19:00 isn't unusual at 18:50. Hours wrap round midnight.
- **Why 20 sessions:** below that, one quiet hour says nothing. Missing history is never unusual (invariant 3: absent evidence is unavailable, not a signal either way).
- **The figures are a priori,** not tuned: 2% and 20 are round numbers a judge can check by hand. Fusion (3.18) learns how much the signal is worth.

## 2. New agent for this customer (`NEW_AGENT_FOR_CUSTOMER`, risk)

A verified agent (`agent_identity` verified) that none of the customer's earlier visits came through (profile `agent_sessions/<agent>`, from the world's history and every observed visit).
- **No record of habits at all** (no profile): unknown, so nothing is cited.
- An unsigned or failed signature names no agent; the authenticity lane covers those.
- This is the customer's view. The bank-wide view ("Agent has no history at this bank", `AGENT_NEW`) is the authenticity lane's, from reputation (item 9).

## 3. The goldens

The test store builder (`engine/tests/golden_store.py`) now plants two facts it used to skip: usual hours ("18:00-22:00" becomes five past sessions in each hour from 18 to 21) and agents used (one past session each). G07 (a stolen mandate used at night) now also cites `UNUSUAL_HOUR`; no golden's action changed.
