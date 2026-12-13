# Toy example (not our code): why one person's visits must never straddle folds. The class is
# made up and has nothing to do with the feature, so an honest score is a coin toss (0.5).
# The books' own script; it writes nothing.
import numpy as np
from sklearn.model_selection import GroupKFold, KFold, cross_val_score
from sklearn.neighbors import KNeighborsClassifier

rng = np.random.default_rng(3)
people, visits = 20, 4
person = np.repeat(np.arange(people), visits)  # who made each of the 80 visits
habit = rng.normal(0, 10, people)[person] + rng.normal(0, 0.1, people * visits)
label = rng.integers(0, 2, people)[person]  # a made-up class per person, unrelated to habit
x = habit.reshape(-1, 1)  # each person's own rhythm, almost the same every visit
model = KNeighborsClassifier(n_neighbors=1)  # "find the most similar visit seen before"
folds = {
    "plain": list(KFold(5, shuffle=True, random_state=0).split(x)),
    "grouped": list(GroupKFold(5).split(x, groups=person)),
}
for name, split in folds.items():
    straddle = {p for fit, held in split for p in set(person[held]) & set(person[fit])}
    score = cross_val_score(model, x, label, cv=split).mean()
    print(
        f"{name:7} folds: {len(straddle):2} of {people} people on both sides, accuracy {score:.2f}"
    )
