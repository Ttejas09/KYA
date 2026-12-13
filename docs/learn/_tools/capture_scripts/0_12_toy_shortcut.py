# Toy example (not our code): why card H08 exists. The books' own script, for chapter 0.12.
# A one-rule "detector" says scam whenever the payee reached the volunteer on a screen.
# Without legitimate cards whose payee also comes from a screen, the rule looks perfect.


def accuracy(sessions):
    right = sum((origin == "screen") == is_scam for origin, is_scam in sessions)
    return right / len(sessions)


# (where the payee came from, is it a scam?), one session per card: H01 H07, H02 H03, H04
paper = [("none", False)] * 2 + [("sheet", False)] * 2 + [("saved", False)]
scams = [("screen", True)] * 2  # H09, H10
screens = [("screen", False)] * 3  # H05, H06, H08: legitimate, payee from a screen

print(f"without H05, H06, H08: {accuracy(paper + scams):.2f}")
print(f"with them:             {accuracy(paper + scams + screens):.2f}")
