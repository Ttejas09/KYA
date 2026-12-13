# Toy example (not our code): one yes/no fact scored alone, the two ways our shortcut check
# flags it (AUC 0.90 or more, or pure: 5+ carriers, 90% on one side). The books' own script.
from sklearn.metrics import roc_auc_score

fraud = [True] * 9 + [False] * 89  # 9 fraud sessions, 89 legitimate ones
facts = {
    "fact A": [True] * 7 + [False] * 2 + [False] * 89,  # on 7 of 9 fraud, no legitimate one
    "fact B": [True] * 4 + [False] * 5 + [True] * 30 + [False] * 59,  # common on both sides
}
for name, flags in facts.items():
    pairs = list(zip(flags, fraud, strict=True))
    hit = sum(f for f, p in pairs if p) / 9  # share of the fraud sessions carrying the fact
    false_alarm = sum(f for f, p in pairs if not p) / 89  # share of the legitimate ones
    auc = 0.5 + (hit - false_alarm) / 2  # one yes/no fact: the area under its ROC curve
    carriers = [p for f, p in pairs if f]
    purity = sum(carriers) / len(carriers)
    flagged = auc >= 0.90 or (len(carriers) >= 5 and purity >= 0.90)
    check = roc_auc_score(fraud, flags)
    print(f"{name}: AUC {auc:.3f} (scikit-learn {check:.3f}), {len(carriers)} carriers,", end=" ")
    print(f"{purity:.0%} fraud -> flagged: {flagged}")
