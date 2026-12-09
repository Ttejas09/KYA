# jobs/: write-time work, outside the scoring path

**Owner:** lead. The pattern rules and the name normaliser are TEAM-ready.
**Design refs:** "Heavy work happens before payment time" (p.21), write-time jobs (p.9).

## Jobs

```
jobs/
  injection_scan/     scans third-party text when it's written (payment-request notes, remarks, merchant names,
                      reviews, support chat): rules + Llama Prompt Guard 2; stores the flag          (p.17)
  name_lookup/        match / close match / no match / unavailable; normalises Indian names (initials, word order,
                      transliteration); shared surname softens a mismatch; availability deliberately < 100%;
                      the scorer never sees raw names                                                (p.18)
  bill_fetch/         BBPS-style amount due                                                          (p.18)
  memory_update/      after each session, in time order: HyperLogLog distinct payers, count-min counts,
                      fingerprint reuse across sign-ups, MinHash near-duplicate sessions, money in-and-out (p.19)
  reputation_update/  per agent and operator: sessions, incidents, hidden-instruction obedience,
                      challenge-answer quality, age; smoothed                                        (p.15)
  test_credit/        ₹1 test credit / cooling-off for high-value payments with no name              (p.19)
  campaign_hotlist/   payees and consumer numbers from confirmed fraud; scenario study only          (p.19)
  slow_lane/          OPTIONAL LLM review of held payments; outside scoring; OFF in every evaluation  (p.6)
```

## Rules

- **The after-session updaters** (`memory_update`, `reputation_update`, mandate counters, profile and payee history) are pure functions: finished session log → list of store writes, each with `effective_ms` = the session's end. The live `service/` runs them on `POST /observe`; training and evaluation run them in their time-ordered replays (`contracts/STATE_STORE.md`).
- **Updaters may read `payment_outcome` events** (they run after the decision). The engine never does.
- Jobs write to the state store, timestamped. The engine reads only what existed before the session's timestamp.
- Name lookups, bill fetches and injection flags reach the scorer **through the log** (as events), not through the store.
- In evaluation replay, jobs update from observed events in time order, never from test labels (p.5). The hot list is the one exception, and it's confined to the campaign-immunity scenario.
- Model weights (Prompt Guard 2) are allowed only in `injection_scan/`. An LLM is allowed only in `slow_lane/`.
- Every job is idempotent and seeded, so re-running a replay gives the same state.
