# Fusion v1: the evidence ledger becomes p_fraud (PLAN 2.12)

**Status:** decided by the lead on 2026-12-12 ("go with all recommendations": D1–D4 below). Design p.12 (the ledger and the output), p.14 (fairness: the class alone never blocks), p.19–20 (fusion, calibration, cost), p.24 (the bot signals). Contract 1.17.0.

## What was built

1. **Fusion in the engine** (`engine/fusion.py`, wired in `engine/score.py` `decide`). An additive logistic model: one baseline per kind of decision (a payment, or a visit with no payment), plus one weight per evidence code present (each code once, as in training). `p_fraud` = the isotonic calibration of that sum, kept within the model's bounds; after calibration each rule finding present still adds at least its minimum log-odds (review fix, below). Each item's points are its weight × −5/ln 2 (5 points doubles the odds, as before). The model is read once at start-up, hash-checked, and refused if any weight breaks its bound, any number isn't finite, or its bounds aren't D4's for its own n; its fingerprint (12 characters of the hash) names it in every decision's versions. With no model, or for a sign-up, fusion is degraded as before (p = 0.5, at least a step-up). **A lane that broke or ran late keeps p_fraud at 0.5 or above** (review fix): fusion can't count what wasn't looked at.
2. **The two bot signals of p.24** (`engine/bot_patterns.py`), as actor-lane risk items: `LOGIN_FAILURE_BURST` (two or more failed logins under 2 s apart; the fastest recorded human retry took 3.9 s, scripts 0.1–0.8 s) and `SCRAPING_PATTERN` (ten or more account pages read with nothing else done; people read at most 4, agents 6, scraping scripts 16–31). They are behaviour, never identity, and fire on every credential-stuffing and scraping visit in train and validation and on no person's or agent's.
3. **The time-ordered replay** (`training/replay.py`): every train and validation session goes through the lanes in time order against one state store, exactly as the live service would see it: seed writes, then at each decision moment `decide` (with the service's counter writes after it), at each visit's end `observe`. Decisions come before observations at the same millisecond. Fitted-generator copies are decided but never write. The test split is refused.
4. **The trainer** (`training/fusion.py`, `python kya.py train fusion` → `models/fusion/`, `results/fusion/`): see "How it is fitted". About 45 s on the lead's laptop; byte-identical on a rerun.
5. **Contract 1.17.0:** a component not built yet (the novelty score, 3.3) is listed in `degraded`, so a decision never claims a novelty score it didn't measure, and forces a step-up as any degraded component does.

## The lead's decisions (D1–D4)

- **D1. The actor class is never a fusion input.** The class's info items carry 0 points and a `MANDATE_ABSENT` set by the class alone (no gateway check in the visit) keeps its step-up floor at 0 points. The class can set a floor, never a score (p.12, p.14). A `MANDATE_ABSENT` from a signed request is a normal input.
- **D2. Rule evidence is learned, but only upwards.** Every authority and authenticity finding with a floor has a minimum weight equal to its old hand points: block 30 points (4.159 log-odds), hold 20 (2.773), step-up 12 (1.664). The model can make a rule weigh more, never less; the floor itself is untouched by any of this.
- **D3. Fusion covers payments and other visits with no payment**, with a baseline per kind, plus the two bot signals. Sign-ups stay degraded until cross-session memory (3.15) gives them evidence of their own.
- **D4. p_fraud stays within 1/(n+2) and (n+1)/(n+2)** for n validation decisions (Laplace's rule of succession): with n decisions, no claim closer to certainty than that. **Correction:** the plan quoted n = 78 (1.25%). Sign-ups are not fused, so n = 58 (34 payments, 24 other visits): **p_fraud ∈ [1.67%, 98.33%]**. See the limits for what this does to small legitimate payments.

## How it is fitted (builder's choices)

- **Rows:** one per replayed decision; columns: 0/1 per code fusion weighs (`counts_in_fusion`: available, not info, not the class alone), and the kind. A visit with several payments counts once in all (each decision weighs 1/n).
- **The fit:** weighted log loss + L2 on the code weights (not the baselines), every weight held inside its bound (risk ≥ 0, support ≤ 0, a rule ≥ its minimum, `learned` free) by projected gradient (FISTA) in numpy. scikit-learn's logistic regression can't bound a weight's sign; this adds no dependency. A code never seen in train ends at its bound.
- **Strength:** 5-fold cross-validation on train, folds by group (a run, or the volunteers sharing a customer; a copy goes with its parent), scored on held-out **real** decisions only. The bot signals and a typical amount separate train perfectly, so the loss keeps falling as the penalty weakens (0.094 at 1e-5) while their weights grow without end. The **one-standard-error rule** (Hastie, Tibshirani and Friedman, §7.10) takes the strongest penalty within one standard error of the best: **3e-4**. The rule was chosen for that train-side reason, before any validation number was compared.
- **Calibration:** isotonic regression from raw log-odds to the fraud rate, fitted on validation only (8 knots, stored as an x/y table the engine interpolates), then clipped to D4's bounds. Every number reported is the engine's own p_fraud (`engine_p` calls `engine/fusion.py` `fuse`), so the report and the scorer can't drift apart.
- **Checks, reported, never tuned on:** the same fit without copies, and without device-keyed, content-reading or bot-signal evidence.

## Results (train + validation; test never read)

1,029 decisions replayed, none skipped. Train: 681 fused decisions (216 real), 273 fraud. Validation: 58, 21 fraud.

| Validation | Log loss | Brier | AUC | Calibration error |
|---|---|---|---|---|
| Before calibration | 0.274 | 0.093 | 0.946 | 0.082 |
| The engine's p_fraud (calibrated on these same 58, so optimistic) | 0.211 | 0.069 | 0.965 | 0.039 |
| Without copies | 0.195 | 0.065 | 0.965 | 0.024 |
| Without device-keyed evidence | same: all already weigh 0 | | | |
| Without content-reading evidence | same: none fires in the data | | | |
| Without the bot signals | 0.375 | 0.125 | 0.871 | 0.044 |

- **The strongest weights:** `SCRAPING_PATTERN` −54 points, `LOGIN_FAILURE_BURST` −53, `AMOUNT_TYPICAL` +38, the block rules at their −30 minimum, `FIRST_TIME_PAYEE` −27, `AGENT_SIGNATURE_VERIFIED` +23, `PAYEE_SAVED_BENEFICIARY` +19. Device-keyed codes ended at 0 and no content-reading code fires in the data (the injection scan, 3.6, isn't built), so those two checks show nothing yet; the model card says so and they run again at every training.
- **Copies:** leaving them out is slightly better on validation (log loss 0.195 against 0.211). Reported, not acted on: choosing by validation would tune on the split that calibrates.
- **Every decision on real data** (1,029, fusion on): no contract problem. Replayed three more times with the actor lane forced to each class: p_fraud moved on **0** decisions, the cheapest action on **0**, and the floor never rose past a step-up. This is a one-off check script (counts only), not a test; the tests prove the same on the 11 goldens with both models.
- **FISTA converges:** at the weakest strength (1e-5) running 400,000 steps instead of 100,000 changes no parameter by more than 3e-5; at 1e-4, by nothing.
- **Latency** (556 visits × 50, quiet machine): p50 1.72 ms, p95 4.94 ms, max 24.8 ms; the models plus fusion 0.67 / 0.95 ms (p50 / p95). A first run beside the review agent's scripts gave p95 8.4 ms and a 226 ms maximum: contention, not the scorer.
- **Final actions on validation** (with the novelty floor): every fraud decision blocked (21 of 21); legitimate payments: step-up 17, hold 2, block 6; legitimate visits with no payment: hold 7, block 5.
- **Goldens** (trained model): every golden reaches its `min_action` (now a test). G04, G07, G08, G11 block at p 0.983; G03 holds (p 0.26); G01 and G02 step up (p 0.017; see the limits).

## Known limits

- **At the dataset's prevalence, legitimate decisions cost a lot.** 36% of validation decisions are fraud, so p_fraud is calibrated to that rate; under the brief's matrix a payment at p = 1.67% is allowed only below ₹1,682 (G01 and G02 pay ₹1,840) and held above about ₹38,000. A real bank would shift the prior to its own rate (0.00068%, `fraud-prevalence.md`); the cost study (4.6) reports both, as the design asks. Nothing is allowed today in any case: the novelty floor (3.3) forces a step-up.
- **No-payment visits** carry the login exposure (up to ₹93,629), so a legitimate visit whose isotonic block holds any fraud (p 0.125) is cheapest to block. The bank asks the scorer only at a payment, so no live visit is stopped by this; it shows in replays and in evaluation.
- **58 validation decisions make a coarse calibration:** isotonic pools neighbours, so one fraud among eight decisions sets their shared p to 0.125, and the chosen strength changes which decisions pool together.
- **Fraud and class are confounded in the data** (every bot session is an attack, every volunteer legitimate). The class is kept out, but evidence only one class produces still carries it: without the bot signals, AUC falls from 0.955 to 0.858.
- **Few agent frauds** (5 train, 4 validation real sessions); codes never seen in train sit at their bound (0, or a rule's minimum) until data shows them.
- **Sign-ups** are degraded until 3.15.
- **A double-clicked wrong password** could make a person's two-failure burst: none of 68 recorded volunteer visits had two failures within 2 s, but five credential-stuffing visits peak at exactly two, so the minimum stays 2. If it happens, G01 would go from a step-up to a hold (the review's example).
- **The one-standard-error rule** uses an unweighted standard error beside a weighted mean (fold sizes are close).
- **Replay's decision-time counter writes** use the decision without fusion (p 0.5): only visits overlapping on one mandate could count differently, and `/observe` corrects every count at the visit's end.

## The independent review

It found no leakage (labels only as the target; test refused; copies never write; strength on train, calibration on validation; replay order as the service's), checked the maths, and found six problems. Five are fixed with tests:

1. **A flat stretch of the isotonic map swallowed a rule.** G02 with an amount breach was blocked by its floor but scored 79 (p 1.67%), because enough support sank the total into the part of the map that no longer moves. Now each rule finding present adds at least its minimum log-odds after calibration: the same case scores 49 (p 0.52). This is D2 made true after calibration, not a new rule.
2. **A late or broken lane lowered p_fraud.** G03 went from a hold (p 0.26) to a step-up (p 1.67%) with its context lane late, because the missing risk items weighed nothing. Now a lane whose weighed evidence may be missing keeps p at 0.5 or above (invariants 3 and 4). A late actor model alone doesn't: its findings are info, so nothing weighed is lost.
3. **A refused POST hid a scrape.** Only a POST the bank accepted counts as doing something.
4. **An allow could list a risk weighed at 0 as a reason.** An allow now shows no risk at all.
5. **The model file:** a NaN passed the checks (every comparison with NaN is false); the bounds weren't tied to n; two trainings shared one version. All refused or fixed (fingerprints for model A too).

The sixth, the two-failure burst on a person, is a limit above. The review also noted that two shortcut checks show nothing yet and that the class check on real data is a script; both are now said where the numbers appear.

## Tests

`engine/tests/test_fusion.py` (a hand-made model: bounds, refusals including NaN and bounds not D4's, inputs counted once, points, calibration limits, a rule still counting after a flat calibration, a late or broken lane never lowering p, an allow showing no risk, the fingerprint in the versions; the 11 goldens with the hand-made and the trained model keep the contract, and the class never moves p_fraud or the cheapest action), `engine/tests/test_bot_patterns.py` (a refused POST can't hide a scrape), `engine/tests/test_goldens.py` (every golden at least its `min_action`), `training/tests/test_replay.py` (what each decision may see; copies never write; test refused), `training/tests/test_fusion_training.py` (the table, a known effect recovered, bounds held against contrary data, the one-standard-error rule, only real decisions scored, calibration from validation alone, the saved model read back by the engine with the same probabilities).
