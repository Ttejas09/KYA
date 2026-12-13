# Toy example (not our code): the tool-calling loop at the heart of an MCP agent.
# The books' own script (Book 2, primer "MCP"). The "model" is a fixed script of replies and the
# "server" is a dict of Python functions, so it runs with no model and no browser. Real MCP
# sends the same kind of tool calls and results as JSON messages to another program.

PAGE = {"url": "/login", "typed": {}}


def browser_type(ref, text):  # what a server's tool does: act, then report back in text
    PAGE["typed"][ref] = text
    return f"typed into {ref}"


def browser_click(ref):
    PAGE["url"] = "/" if ref == "e4" else PAGE["url"]
    return f"clicked {ref}; page is now {PAGE['url']}"


SERVER_TOOLS = {"browser_type": browser_type, "browser_click": browser_click}

SCRIPTED_MODEL = iter(  # each reply is either a tool call or a final answer
    [
        {"tool": "browser_type", "args": {"ref": "e2", "text": "C0101"}},
        {"tool": "browser_type", "args": {"ref": "e3", "text": "********"}},
        {"tool": "browser_click", "args": {"ref": "e4"}},
        {"answer": "Logged in."},
    ]
)

messages, MAX_STEPS = [{"role": "user", "content": "Log in to the bank."}], 40
for step in range(MAX_STEPS):
    reply = next(SCRIPTED_MODEL)  # a real loop sends `messages` and the tool list to the model
    if "tool" not in reply:  # no tool call: the model is done
        print(f"step {step}: model answers {reply['answer']!r}")
        break
    result = SERVER_TOOLS[reply["tool"]](**reply["args"])  # the server runs the tool
    messages.append({"role": "tool", "content": result})  # its result goes back to the model
    print(f"step {step}: model calls {reply['tool']}{reply['args']} -> {result}")
print(f"{len(messages)} messages in the conversation")
