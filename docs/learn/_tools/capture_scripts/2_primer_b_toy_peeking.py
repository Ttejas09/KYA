# Toy example (not our code): why the test split is used once. Fifty "models" that only guess
# are scored on a 60-session test split; the best is then tried on fresh sessions.
# The books' own script; it writes nothing.
import random


def answer(session):  # the truth for a made-up session: fraud or not, half and half
    return random.Random(f"truth {session}").random() < 0.5


def guess(model, session):  # every model is a coin: it knows nothing
    return random.Random(f"model {model} {session}").random() < 0.5


def accuracy(model, sessions):
    return sum(guess(model, s) == answer(s) for s in sessions) / len(sessions)


test = range(60)
fresh = range(1_000, 11_000)
best = max(range(50), key=lambda m: accuracy(m, test))
print(f"best of 50 models on the test split: model {best}, {accuracy(best, test):.2f} right")
print(f"the same model on 10,000 new sessions: {accuracy(best, fresh):.2f} right")
