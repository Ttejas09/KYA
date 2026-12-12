# KYA evaluation: test split

## Required metrics (95% bootstrap intervals over sessions)

| Metric | Value |
|---|---|
| sessions | 137 [137, 137] |
| fraud | 44 [34, 54] |
| macro_f1 | 0.987 [0.9648, 1] |
| recall/human | 1 [1, 1] |
| recall/scripted_bot | 1 [1, 1] |
| recall/llm_agent | 0.9762 [0.9398, 1] |
| roc_auc/full | 0.9271 [0.8711, 0.974] |
| pr_auc/full | 0.8473 [0.7271, 0.9418] |
| roc_auc/unseen framework | 0.5484 [0.3067, 0.8033] |
| pr_auc/unseen framework | 0.0267 [0.0101, 0.0986] |
| roc_auc/unseen styles | 0.3387 [0.2912, 0.3823] |
| pr_auc/unseen styles | 0.0106 [0.0097, 0.0421] |
| cost_per_1000/KYA/dataset | 1.413e+06 [9.319e+05, 1.958e+06] |
| cost_per_1000/KYA/real | 1.662e+05 [1.315e+05, 2.014e+05] |
| cost_per_1000/allow-all/dataset | 3.882e+07 [2.718e+07, 5.233e+07] |
| cost_per_1000/allow-all/real | 821.9 [663.4, 1,047] |
| cost_per_1000/rule baseline (v1.0.0)/dataset | 1.867e+07 [1.278e+07, 2.494e+07] |
| cost_per_1000/rule baseline (v1.0.0)/real | 2.169e+04 [1.517e+04, 3.363e+04] |
| cost_per_1000/block every agent/dataset | 2.64e+07 [1.867e+07, 3.36e+07] |
| cost_per_1000/block every agent/real | 4.092e+05 [3.679e+05, 4.49e+05] |
| reason_coverage | 1 [1, 1] |
| latency p50 / p95 / p99 (ms, 13th Gen Intel(R) Core(TM) i7-13620H) | 1.626 / 5.571 / 7.335 (budget 100) |

Hard mode (a stretch goal in the brief, p.6) was not run: every recorded session is
mimicry level 0, so the mimicry dial below has one level. The mimicry code exists
(actors/bots/mimicry.py, actors/agents/mimicry.py, `kya.py plan --hard-mode`).

## Mimicry dial

```
{
 "0": {
  "sessions": 120,
  "detected_as_software": 1.0,
  "class_right": 0.9833333333333333,
  "cost_per_1000": 1608321.6666666667
 }
}
```

## Ablation ladder

```
{
 "allow-all": {
  "dataset": 38820993.72262774,
  "real": 821.9463125454545
 },
 "rules": {
  "dataset": 18671341.313868612,
  "real": 21685.19502390616
 },
 "actor lane": {
  "dataset": 1982937.0802919709,
  "real": 216381.48961317498
 },
 "+ authority": {
  "dataset": 1476726.2773722627,
  "real": 159167.6818456989
 },
 "+ allegiance": {
  "dataset": 1464317.5182481753,
  "real": 140888.2362543011
 },
 "full system": {
  "dataset": 1413128.4671532847,
  "real": 166155.4346370088
 }
}
```

## Schema stress

```
{
 "extended (as recorded)": {
  "roc_auc": 0.9270527859237537,
  "pr_auc": 0.8473285329695611,
  "cost_per_1000": 1413128.4671532847
 },
 "base": {
  "roc_auc": 0.521871945259042,
  "pr_auc": 0.37345063753118357,
  "cost_per_1000": 1663316.788321168
 },
 "extended, no name lookup": {
  "roc_auc": 0.8614369501466275,
  "pr_auc": 0.7194526108919651,
  "cost_per_1000": 1406924.0875912409
 },
 "base, no name lookup": {
  "roc_auc": 0.521871945259042,
  "pr_auc": 0.37345063753118357,
  "cost_per_1000": 1663316.788321168
 },
 "automation flag lost by to_base()": {
  "sessions": 42,
  "of": 137
 }
}
```

## Cost sensitivity

```
{
 "default matrix": 1413128.4671532847,
 "challenge cost (labelled variant)": {
  "₹0": 1411522.6277372262,
  "₹5": 1411924.0875912409,
  "₹10": 1412325.5474452556,
  "₹20": 1413128.4671532847
 },
 "fraud prevalence": {
  "dataset": {
   "KYA": 1413128.4671532847,
   "allow-all": 38820993.72262774,
   "rule baseline (v1.0.0)": 18671341.313868612,
   "block every agent": 26396117.518248174
  },
  "1.00000%": {
   "KYA": 204956.06011730206,
   "allow-all": 1208744.5772727272,
   "rule baseline (v1.0.0)": 601985.0920821116,
   "block every agent": 1217758.8790322582
  },
  "0.10000%": {
   "KYA": 170011.73504398827,
   "allow-all": 120874.45772727273,
   "rule baseline (v1.0.0)": 79359.7995307918,
   "block every agent": 489517.82338709675
  },
  "0.01000%": {
   "KYA": 166517.3025366569,
   "allow-all": 12087.445772727273,
   "rule baseline (v1.0.0)": 27097.270275659823,
   "block every agent": 416693.71782258066
  },
  "0.00068%": {
   "KYA": 166155.4346370088,
   "allow-all": 821.9463125454545,
   "rule baseline (v1.0.0)": 21685.19502390616,
   "block every agent": 409152.37711301073
  }
 },
 "non-monetary exposure": {
  "x0.5": 763876.2773722628,
  "x1": 1413128.4671532847,
  "x2": 2711632.8467153283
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
  "false_positive_hold_or_block": 0.058823529411764705,
  "step_up": 0.29411764705882354
 },
 "all legitimate people": {
  "sessions": 17,
  "false_positive_hold_or_block": 0.058823529411764705,
  "step_up": 0.29411764705882354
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

## Grid alignment

```
{
 "human": {
  "sessions": 17,
  "pointer_clicks": 154,
  "css_grid_10_share": 0.006493506493506494,
  "norm1000_grid_10_share": 0.012987012987012988
 },
 "other software": {
  "sessions": 105,
  "pointer_clicks": 297,
  "css_grid_10_share": 0.0,
  "norm1000_grid_10_share": 0.006734006734006734
 },
 "screenshot agent (midscene)": {
  "sessions": 15,
  "pointer_clicks": 71,
  "css_grid_10_share": 0.0,
  "norm1000_grid_10_share": 0.014084507042253521
 }
}
```
