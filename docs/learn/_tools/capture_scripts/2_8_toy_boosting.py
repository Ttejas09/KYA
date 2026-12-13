# Toy example (not our code): gradient boosting with one-question trees ("stumps").
# Eight made-up visits: (requests a minute, 1 if a scripted bot drove it).
visits = [(3, 0), (5, 0), (8, 0), (12, 1), (40, 0), (90, 1), (150, 1), (200, 1)]
score = [0.5] * len(visits)  # before any tree: no idea, 0.5 for every visit
LEARNING_RATE = 0.5  # each tree's say is cut to half, so no single tree decides


def best_stump(residual):
    """The question 'rate <= t?' whose two leaf averages fit what is still wrong best."""
    best = None
    for t, _ in visits[:-1]:
        left = [r for (x, _), r in zip(visits, residual, strict=True) if x <= t]
        right = [r for (x, _), r in zip(visits, residual, strict=True) if x > t]
        lv, rv = sum(left) / len(left), sum(right) / len(right)
        err = sum((r - lv) ** 2 for r in left) + sum((r - rv) ** 2 for r in right)
        if best is None or err < best[0]:
            best = (err, t, lv, rv)
    return best


for n in range(1, 6):
    # what the trees so far still get wrong, visit by visit
    residual = [y - s for (_, y), s in zip(visits, score, strict=True)]
    _, t, lv, rv = best_stump(residual)
    score = [
        s + LEARNING_RATE * (lv if x <= t else rv) for (x, _), s in zip(visits, score, strict=True)
    ]
    print(f"tree {n}: rate <= {t:>3}?  scores:", " ".join(f"{s:.2f}" for s in score))
