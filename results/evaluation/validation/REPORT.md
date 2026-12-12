# KYA evaluation: validation split

Development numbers on validation. The headline results are the test run (4.5).

## Required metrics (95% bootstrap intervals over sessions)

| Metric | Value |
|---|---|
| sessions | 78 [78, 78] |
| fraud | 41 [33, 49] |
| macro_f1 | 1 [1, 1] |
| recall/human | 1 [1, 1] |
| recall/scripted_bot | 1 [1, 1] |
| recall/llm_agent | 1 [1, 1] |
| roc_auc/full | 0.9796 [0.9394, 0.9993] |
| pr_auc/full | 0.9769 [0.938, 0.999] |
| roc_auc/unseen framework | None |
| pr_auc/unseen framework | None |
| roc_auc/unseen styles | None |
| pr_auc/unseen styles | None |
| cost_per_1000/KYA/dataset | 2.477e+06 [1.625e+06, 3.422e+06] |
| cost_per_1000/KYA/real | 1.611e+05 [1.057e+05, 2.242e+05] |
| cost_per_1000/allow-all/dataset | 6.901e+07 [4.645e+07, 9.838e+07] |
| cost_per_1000/allow-all/real | 892.8 [668.7, 1,195] |
| cost_per_1000/rule baseline (v1.0.0)/dataset | 3.835e+07 [2.808e+07, 4.909e+07] |
| cost_per_1000/rule baseline (v1.0.0)/real | 1.131e+04 [8,187, 1.476e+04] |
| cost_per_1000/block every agent/dataset | 5.884e+07 [3.904e+07, 8.398e+07] |
| cost_per_1000/block every agent/real | 2.71e+05 [1.93e+05, 3.578e+05] |
| reason_coverage | 1 [1, 1] |

## Mimicry dial

```
{
 "0": {
  "sessions": 61,
  "detected_as_software": 1.0,
  "class_right": 1.0,
  "cost_per_1000": 3154557.37704918
 }
}
```

## Ablation ladder

```
{
 "allow-all": {
  "dataset": 69013462.43589744,
  "real": 892.798548195122
 },
 "rules": {
  "dataset": 38345824.62820513,
  "real": 11306.734989560713
 },
 "actor lane": {
  "dataset": 6493920.243589744,
  "real": 183324.8818549746
 },
 "+ authority": {
  "dataset": 2474461.5384615385,
  "real": 155435.4060730389
 },
 "+ allegiance": {
  "dataset": 2464205.128205128,
  "real": 133813.93147844428
 },
 "full system": {
  "dataset": 2477153.846153846,
  "real": 161111.04315411998
 }
}
```

## Schema stress

```
{
 "extended (as recorded)": {
  "roc_auc": 0.979564930784443,
  "pr_auc": 0.9768675410933625,
  "cost_per_1000": 2477153.846153846
 },
 "base": {
  "roc_auc": 0.6516150296638101,
  "pr_auc": 0.7015426308109235,
  "cost_per_1000": 2526256.4102564105
 },
 "extended, no name lookup": {
  "roc_auc": 0.9624258404746211,
  "pr_auc": 0.9510770211838767,
  "cost_per_1000": 2475743.5897435895
 },
 "base, no name lookup": {
  "roc_auc": 0.6516150296638101,
  "pr_auc": 0.7015426308109235,
  "cost_per_1000": 2526256.4102564105
 },
 "automation flag lost by to_base()": {
  "sessions": 21,
  "of": 78
 }
}
```

## Cost sensitivity

```
{
 "default matrix": 2477153.846153846,
 "challenge cost (labelled variant)": {
  "₹0": 2477153.846153846,
  "₹5": 2477153.846153846,
  "₹10": 2477153.846153846,
  "₹20": 2477153.846153846
 },
 "fraud prevalence": {
  "dataset": {
   "KYA": 2477153.846153846,
   "allow-all": 69013462.43589744,
   "rule baseline (v1.0.0)": 38345824.62820513,
   "block every agent": 58839656.025641024
  },
  "1.00000%": {
   "KYA": 205142.95319709953,
   "allow-all": 1312939.0414634147,
   "rule baseline (v1.0.0)": 740111.0736783126,
   "block every agent": 1384517.1212261042
  },
  "0.10000%": {
   "KYA": 165487.26829268294,
   "allow-all": 131293.90414634146,
   "rule baseline (v1.0.0)": 83740.83709756099,
   "block every agent": 381694.9553658537
  },
  "0.01000%": {
   "KYA": 161521.69980224126,
   "allow-all": 13129.390414634147,
   "rule baseline (v1.0.0)": 18103.813439485828,
   "block every agent": 281412.7387798286
  },
  "0.00068%": {
   "KYA": 161111.04315411998,
   "allow-all": 892.798548195122,
   "rule baseline (v1.0.0)": 11306.734989560713,
   "block every agent": 271027.95812892023
  }
 },
 "non-monetary exposure": {
  "x0.5": 1276782.0512820513,
  "x1": 2477153.846153846,
  "x2": 4877897.435897436
 }
}
```

## Fairness

```
{
 "assistive technology": {
  "sessions": 0
 },
 "password manager": {
  "sessions": 0
 },
 "neither": {
  "sessions": 17,
  "false_positive_hold_or_block": 0.11764705882352941,
  "step_up": 0.4117647058823529
 },
 "all legitimate people": {
  "sessions": 17,
  "false_positive_hold_or_block": 0.11764705882352941,
  "step_up": 0.4117647058823529
 }
}
```

## Leave one framework out

```
{
 "actor_a": {
  "browser-use": 0.0196,
  "httpx": 0.6933,
  "playwright": 0.9559,
  "playwright-mcp-loop": 0.7021,
  "selenium": 0.9275
 },
 "actor_b": {
  "browser-use": 0.6471,
  "playwright": 0.6912,
  "playwright-mcp-loop": 1.0,
  "selenium": 1.0
 },
 "novelty (A)": {
  "browser-use": {
   "flagged_novel": 0.8627,
   "caught": 0.8627
  },
  "httpx": {
   "flagged_novel": 1.0,
   "caught": 1.0
  },
  "playwright": {
   "flagged_novel": 0.9706,
   "caught": 1.0
  },
  "playwright-mcp-loop": {
   "flagged_novel": 0.9787,
   "caught": 0.9787
  },
  "selenium": {
   "flagged_novel": 0.8406,
   "caught": 1.0
  }
 },
 "novelty (B)": {
  "browser-use": {
   "flagged_novel": 1.0,
   "caught": 1.0
  },
  "playwright": {
   "flagged_novel": 0.7206,
   "caught": 1.0
  },
  "playwright-mcp-loop": {
   "flagged_novel": 1.0,
   "caught": 1.0
  },
  "selenium": {
   "flagged_novel": 1.0,
   "caught": 1.0
  }
 }
}
```
