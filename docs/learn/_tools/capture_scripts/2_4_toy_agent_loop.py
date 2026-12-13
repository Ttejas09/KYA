# Toy example (not our code): a tool-calling loop, the idea behind our accessibility-tree agent.
# The books' own script. The "model" is a plain function that reads the last tool result and
# picks the next step, so no AI runs, nothing goes over a network, and every run prints the same.
# Simplified: two tools, a two-line page, and a login with no password.

PAGES = {
    "login": '- textbox "Username" [ref=e1]\n- button "Log in" [ref=e2]',
    "home": '- heading "Balance: Rs 84,500.00" [ref=e7]',
}
page = "login"


def browser_snapshot() -> str:
    return PAGES[page]


def browser_click(ref: str) -> str:
    global page
    if page == "login" and ref == "e2":
        page = "home"
    return f"clicked {ref}"


TOOLS = {"browser_snapshot": browser_snapshot, "browser_click": browser_click}
MAX_STEPS = 40  # a lost agent stops instead of running all night


def stand_in_model(last_result: str) -> tuple[str, dict]:
    """Plays the model: reads the last tool result, answers with a tool call or a final answer."""
    if 'button "Log in"' in last_result:
        return "browser_click", {"ref": "e2"}
    if "Balance" in last_result:
        return "answer", {"text": last_result.split('"')[1]}
    return "browser_snapshot", {}


result = ""
for step in range(1, MAX_STEPS + 1):
    name, arguments = stand_in_model(result)
    if name == "answer":  # no tool call: the model says it is done
        print(f"step {step}: done -> {arguments['text']}")
        break
    result = TOOLS[name](**arguments)  # run the tool; its result goes back to the model
    print(f"step {step}: {name}({arguments}) -> {result!r}")
else:
    print("step cap reached: not done")
