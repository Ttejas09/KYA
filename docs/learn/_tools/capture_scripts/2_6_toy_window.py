# Toy example (not our code): score a long visit on its last few events, but keep the bank's own.
# The books' own script for chapter 2.6. Plain Python, nothing imported, nothing written.

WINDOW = 5  # ours keeps 3,000 events; 5 keeps the toy small
SERVER = {"page_view", "transaction"}  # events the bank's own server writes

visit = [("page_view", "payee typed on /payees")]
visit += [("click", f"junk {n}") for n in range(1, 9)]  # browser events: cheap to send in bulk
visit += [("transaction", "the payment")]


def last_window(events):
    return events[-WINDOW:]


def window_plus_server(events):
    start = len(events) - WINDOW
    return [e for n, e in enumerate(events) if n >= start or e[0] in SERVER]


print(f"the visit: {len(visit)} events")
print("last 5 only:       ", [what for _, what in last_window(visit)])
print("last 5 + server:   ", [what for _, what in window_plus_server(visit)])
