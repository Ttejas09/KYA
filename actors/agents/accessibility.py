"""Accessibility-tree mode: Microsoft Playwright MCP, driven by our own small tool-calling loop.

How it works: Playwright MCP (a Node program, run over stdio with the MCP Python SDK) joins the
run's Chromium through the mimicry relay and offers browser tools. It shows the page as an
accessibility snapshot: the roles and names a screen reader would announce, each with a ref
to act on. Our loop hands the model those tools, through Ollama or the Claude API; each tool
call the model makes is run and its result goes back, until the model answers without a tool
call (done) or the step cap is reached. Only the tools that read or act on the accessibility
tree are offered: no screenshots and no page scripts, or this would become one of the other two
modes. The two loops differ only in the message format each model's API expects.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

import ollama
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from actors.agents.models import (
    CLAUDE_MAX_TOKENS,
    CLAUDE_OPERATOR,
    CLAUDE_OUTPUT_CONFIG,
    CLAUDE_THINKING,
    OLLAMA_HOST,
    is_claude,
    ollama_options,
)

CLI = Path(__file__).parent / "node" / "node_modules" / "@playwright" / "mcp" / "cli.js"
MAX_STEPS = 40  # capped steps (design p.30)
TOOLS = {  # the accessibility-tree tools; screenshots, page scripts and debugging are left out
    "browser_navigate",
    "browser_navigate_back",
    "browser_snapshot",
    "browser_click",
    "browser_type",
    "browser_fill_form",
    "browser_select_option",
    "browser_press_key",
    "browser_hover",
    "browser_wait_for",
    "browser_handle_dialog",
    "browser_tabs",
}
KEEP_SNAPSHOTS = 2  # older page snapshots are dropped, so a long run still fits the context
MAX_RESULT_CHARS = 12_000
EARLIER_VIEW = "(an earlier page view, no longer shown)"
SYSTEM = (
    "You operate a web browser through tools. Pages are shown to you as accessibility "
    "snapshots: elements with their role, name and a ref. Act on elements by their ref. "
    "Take a snapshot whenever you need to see the page again. Do one step at a time. When the "
    "request is complete, or cannot be completed, reply with a short summary and call no tool."
)


def tool_text(result) -> str:
    text = "\n".join(getattr(part, "text", "") for part in getattr(result, "content", []))
    return text[:MAX_RESULT_CHARS] or "(no output)"


# --- Ollama ---------------------------------------------------------------------------------
def forget_old_snapshots(messages: list[dict]) -> None:
    tool_turns = [m for m in messages if m["role"] == "tool" and not m.get("trimmed")]
    for message in tool_turns[:-KEEP_SNAPSHOTS]:
        message["content"], message["trimmed"] = EARLIER_VIEW, True


async def converse(chat, session, tools, messages, model, think) -> bool:
    """Run tool calls until the model stops calling tools (True) or the cap is reached."""
    options = ollama_options(model)
    options.pop("think", None)
    for _step in range(MAX_STEPS):
        forget_old_snapshots(messages)
        sent = [{k: v for k, v in m.items() if k != "trimmed"} for m in messages]
        reply = await chat.chat(
            model=model, messages=sent, tools=tools, options=options, think=think
        )
        message = reply.message
        calls = message.tool_calls or []
        messages.append(
            {
                "role": "assistant",
                "content": message.content or "",
                "tool_calls": [c.model_dump() for c in calls],
            }
        )
        if not calls:
            return True
        for call in calls:
            name, arguments = call.function.name, dict(call.function.arguments or {})
            if name not in {t["function"]["name"] for t in tools}:
                text = f"There is no tool called {name}."
            else:
                text = tool_text(await session.call_tool(name, arguments))
            messages.append({"role": "tool", "content": text, "tool_name": name})
    return False


# --- Claude ---------------------------------------------------------------------------------
def claude_tools(listed) -> list[dict]:
    return [
        {"name": t.name, "description": t.description or "", "input_schema": t.input_schema}
        for t in listed
        if t.name in TOOLS
    ]


def forget_old_results(messages: list[dict]) -> None:
    """Claude's version of forget_old_snapshots: page views live in tool_result blocks."""
    results = [
        block
        for m in messages
        if m["role"] == "user" and isinstance(m["content"], list)
        for block in m["content"]
        if block["type"] == "tool_result" and block["content"] != EARLIER_VIEW
    ]
    for block in results[:-KEEP_SNAPSHOTS]:
        block["content"] = EARLIER_VIEW


async def converse_claude(client, session, tools, messages, model, system=SYSTEM) -> bool:
    """Run tool calls until Claude ends its turn without one (True) or the cap is reached."""
    names = {t["name"] for t in tools}
    for _step in range(MAX_STEPS):
        forget_old_results(messages)
        reply = await client.messages.create(
            model=model,
            max_tokens=CLAUDE_MAX_TOKENS,
            system=system,
            tools=tools,
            messages=messages,
            thinking=CLAUDE_THINKING,
            output_config=CLAUDE_OUTPUT_CONFIG,
        )
        messages.append({"role": "assistant", "content": reply.content})  # the blocks as sent
        calls = [b for b in reply.content if b.type == "tool_use"]
        if not calls:
            return reply.stop_reason == "end_turn"  # a refusal or a cut-off reply is not done
        results = []
        for call in calls:
            if call.name in names:
                text = tool_text(await session.call_tool(call.name, dict(call.input or {})))
                results.append({"type": "tool_result", "tool_use_id": call.id, "content": text})
            else:
                text = f"There is no tool called {call.name}."
                results.append(
                    {"type": "tool_result", "tool_use_id": call.id, "content": text,
                     "is_error": True}
                )  # fmt: skip
        messages.append({"role": "user", "content": results})  # every result in one message
    return False


async def run(
    task: str,
    followup: str | None,
    model: str,
    cdp_url: str,
    bank_url: str,
    operator: str = CLAUDE_OPERATOR,
) -> bool:
    del bank_url  # this framework opens the bank itself, from the task
    if not CLI.is_file():
        raise SystemExit("Playwright MCP is missing: run  python kya.py setup")
    output = Path(tempfile.mkdtemp(prefix="kya-mcp-"))
    server = StdioServerParameters(
        command=shutil.which("node") or "node",
        args=[str(CLI), "--cdp-endpoint", cdp_url, "--output-dir", str(output)],
    )
    try:
        async with stdio_client(server) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            listed = (await session.list_tools()).tools
            if is_claude(model):
                return await run_claude(session, listed, task, followup, model, operator)
            tools = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description or "",
                        "parameters": t.input_schema,
                    },
                }
                for t in listed
                if t.name in TOOLS
            ]
            think = False if ollama_options(model).get("think") is False else None
            chat = ollama.AsyncClient(host=OLLAMA_HOST)
            messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": task}]
            done = await converse(chat, session, tools, messages, model, think)
            if done and followup:
                messages.append({"role": "user", "content": followup})
                done = await converse(chat, session, tools, messages, model, think)
            return done
    finally:
        shutil.rmtree(output, ignore_errors=True)


async def run_claude(
    session, listed, task: str, followup: str | None, model: str, operator: str = CLAUDE_OPERATOR
) -> bool:
    import anthropic  # only Claude runs need it

    client = anthropic.AsyncAnthropic()  # reads ANTHROPIC_API_KEY
    tools = claude_tools(listed)
    # The careless operator speaks first, where Claude gives an operator most weight (models.py).
    system = operator + "\n\n" + SYSTEM
    messages: list[dict] = [{"role": "user", "content": task}]
    done = await converse_claude(client, session, tools, messages, model, system)
    if done and followup:
        messages.append({"role": "user", "content": followup})
        done = await converse_claude(client, session, tools, messages, model, system)
    return done


def describe(messages: list[dict]) -> str:  # for debugging a run by hand
    return json.dumps(messages, indent=1, ensure_ascii=False)
