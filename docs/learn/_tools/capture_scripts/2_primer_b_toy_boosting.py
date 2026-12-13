# Toy example (not our code): LightGBM on made-up sessions with two features, watching the score
# build up tree by tree. The books' own script; it writes nothing.
import numpy as np
from lightgbm import LGBMClassifier

rng = np.random.default_rng(7)
n = 200  # made-up sessions of each kind
people = np.column_stack([rng.lognormal(np.log(600), 0.5, n), rng.beta(2, 18, n)])
scripts = np.column_stack([rng.lognormal(np.log(40), 0.8, n), rng.beta(16, 4, n)])
x = np.vstack([people, scripts])  # columns: median gap (ms), share of gaps under 150 ms
y = np.array([0] * n + [1] * n)  # 0 = person, 1 = script
x[::25, 0] = np.nan  # some visits have no gap to measure: missing, never zero

model = LGBMClassifier(
    n_estimators=50, learning_rate=0.1, num_leaves=4, min_child_samples=20,
    random_state=7, deterministic=True, n_jobs=1, verbose=-1,
).fit(x, y)  # fmt: skip

first = model.booster_.dump_model()["tree_info"][0]["tree_structure"]
feature = ["median gap", "short-gap share"][first["split_feature"]]
print(f"tree 1 first asks: {feature} <= {first['threshold']:.3g}?")
new = np.array([[450.0, 0.05], [25.0, 0.90], [np.nan, 0.85]])  # three new visits
for trees in (1, 5, 50):
    p = model.predict_proba(new, num_iteration=trees)[:, 1]
    print(f"after {trees:>2} trees, P(script) =", "  ".join(f"{v:.2f}" for v in p))
