"""The fitted generator (design p.26, PLAN 3.20): more training sessions, copied from real ones.

The brief asks for at least 1,000 labelled sessions; the batch holds 515 kept real ones. The
generator adds copies of real train sessions, to the train split only, under the rules the lead
chose (docs/decisions/dataset-v1.md §4, "same-customer copies"):

- a copy is the same customer doing the same thing: the same pages, the same payees, amounts and
  mandate, the same events in the same order. Only its moment and its pace change;
- it is placed just before its parent, after anything about that customer last changed (their
  previous session, a new payee, a phone key, the mandate's issue, the agent's registration or
  revocation), so the state store shows it exactly what it showed the parent, and every rule
  lane gives the copy the parent's answer. Its label is the parent's, true by construction;
- its pace leans part-way toward a real train session of the same kind (people; a bot
  framework on the same task; an agent framework on the same model), so the copies vary in
  speed the way real actors do, without becoming actors that never existed;
- fraud and legitimate, attack and twin, are copied alike (2 per session, 2 more per card run),
  so "generated" can't become a fraud signal.

Files: moments.py (when each fact a copy depends on last changed), pace.py (the new pace),
copies.py (which sessions, where, and the files in data/generated/). `python kya.py dataset
generate`; then `dataset build` takes the copies in. The realism check (a classifier must not
tell copies from real sessions) is in training/realism.py, because it needs the engine's actor
features, which simulation/ may not import.
"""
