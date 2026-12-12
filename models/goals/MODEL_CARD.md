# Goal-drift Markov models (`goals-1.0.0`)

Design p.17, PLAN 3.7. Written by `python kya.py train goals` (training/goals.py); read by engine/goals.py.

- **What:** one first-order Markov chain of page sections per goal, add-half smoothing; the goal is the chain that makes the visit most likely.
- **Data:** legitimate, real train sessions whose scenario names their task; generator copies left out; test never read.
- **Threshold:** the drift margin is the smallest of ln 2, ln 4, ln 8, ln 16, ln 32 with at most 5% of legitimate validation payments called drift.
- **Known limits:** six goals from short page routes; the bank has few sections, so `pay a saved payee` and `add a payee, then transfer` differ mostly by `+payee`.

## Metrics

```json
{
 "train": {
  "sessions": 97,
  "pay_bill": 15,
  "pay_saved_payee": 17,
  "check_balance": 13,
  "add_payee_transfer": 19,
  "pay_request": 18,
  "merchant_purchase": 15
 },
 "validation_goal_accuracy": {
  "accuracy": 0.81,
  "n": 21,
  "pay_bill": "3/3",
  "merchant_purchase": "4/4",
  "pay_saved_payee": "2/2",
  "add_payee_transfer": "4/5",
  "check_balance": "0/3",
  "pay_request": "4/4"
 },
 "train_goal_accuracy": {
  "accuracy": 0.67,
  "n": 97,
  "pay_bill": "11/15",
  "merchant_purchase": "14/15",
  "pay_saved_payee": "14/17",
  "add_payee_transfer": "13/19",
  "check_balance": "1/13",
  "pay_request": "12/18"
 },
 "drift_margin": 0.6931,
 "validation_false_drift_rate": 0.0,
 "validation_payments_read": 18
}
```
