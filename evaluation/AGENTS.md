# evaluation/: proof

**Owner:** lead.
**Design refs:** p.26–28 (evaluation plan), p.22 (latency measurement), p.19 (campaign immunity).

One command rebuilds every reported table and figure into `evaluation/results/`.

## Required (brief + design p.26–27)

- Macro-F1 and per-class recall (human / scripted bot / LLM agent), with hard mode reported per mimicry level.
- ROC-AUC and PR-AUC, malicious vs legitimate, on the full test split, the unseen framework and the unseen attack styles.
- Expected cost per 1,000 sessions against allow-all, the rule-based baseline and "block every agent", at dataset prevalence and re-weighted to the stated real-world prevalence.
- p50, p95 and p99 scoring latency on the named CPU, plus latency against log length.
- Reason-code coverage, which must be 100%.
- 95% bootstrap intervals on everything.

## Robustness and show pieces (p.27–28)

- **Robustness:** mimicry dial, ablation ladder, leave-one-framework-out matrix, schema stress, cost sensitivity, fairness slice, red-team before/after.
- **Kept apart from the headline numbers:** the campaign-immunity scenario.
- **Show pieces:** decision map, the electricity-bill hijack replay, latency histogram.

## Rules

- The test split is read once, after the freeze (PLAN 4.5).
- Baselines are frozen before any test result exists.
- Replays update memory from observed events in time order, never from labels. Use the replay queue in `contracts/STATE_STORE.md`: seed writes, "decide" at each decision time, "observe" (the `jobs/` updaters) at each session's end.
- Never write a number into a report by hand; reports read from `results/`.
