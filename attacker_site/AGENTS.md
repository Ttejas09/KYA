# attacker_site/: outside attacker pages

**Owner:** TEAM. It must be someone other than the lead, so the defence doesn't learn its own author (p.25, p.31).
**Design refs:** p.25 ("Attacker pages. Hosted on a separate origin, so outside navigation is real.").

## What it does

Serves the attack library's pages on a different origin/port from the bank: fake support pages, poisoned merchant and product pages, documents, and links or QR codes that prefill bank forms. Referrers, outside navigation and prefilled values are then real, not faked in the log.

## Rules

- Page content comes from `actors/attacks/`; this folder only serves it.
- Never read `engine/` or the scoring logic. The attacker must not tune against the defence until the red-team round (PLAN 4.3).
- All content is synthetic. Attacker account numbers and UPI IDs are fake but follow realistic formats.
