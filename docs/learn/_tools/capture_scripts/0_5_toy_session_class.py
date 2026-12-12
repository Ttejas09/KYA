# Toy example (not our code): the design's rule for one session's class (design p.6).
# Ours is split across common/contracts.py (_segment_problems) and simulation/dataset/checks.py.


def session_class(segment_classes, submitter=None):
    non_human = set(segment_classes) - {"human"}
    if not non_human:
        return "human"  # only people drove it
    if len(non_human) == 1:
        return non_human.pop()  # any non-human segment makes the session non-human
    return submitter  # a bot and an LLM agent: whoever submitted the payment wins


print(session_class(["human"]))
print(session_class(["human", "llm_agent"]))
print(session_class(["scripted_bot", "llm_agent"], submitter="llm_agent"))
print(session_class(["scripted_bot", "llm_agent"], submitter="scripted_bot"))
