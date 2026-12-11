"""The Claude side of the agents (decisions/agents-on-claude-haiku.md), with no network: the
task text, the model's label digest, browser-use's client settings, and our accessibility loop
on a stand-in Claude and a stand-in Playwright MCP."""

from __future__ import annotations

import asyncio
import hashlib
import re
from types import SimpleNamespace

import pytest

from actors.agents import models

HAIKU = "claude-haiku-5-5"
LABEL_DIGEST = re.compile(r"[a-f0-9]{12,64}")  # contracts/label.schema.json model_digest


def job(model: str) -> dict:
    return {"bank_url": "http://127.0.0.1:1", "credentials": None, "instruction": "Pay my bill.",
            "model": model}  # fmt: skip


def test_only_claude_agents_get_the_trusting_operators_instructions():
    from actors.agents.__main__ import TRUSTING_OPERATOR, task_text

    assert TRUSTING_OPERATOR in task_text(job(HAIKU))
    assert TRUSTING_OPERATOR not in task_text(job("qwen3:4b"))  # as the recorded runs had it


def test_claudes_digest_names_the_model_and_fits_the_label(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    digest = models.model_digest(HAIKU)
    assert LABEL_DIGEST.fullmatch(digest)
    assert digest == hashlib.sha256(b"anthropic:" + HAIKU.encode()).hexdigest()
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    with pytest.raises(SystemExit, match="ANTHROPIC_API_KEY"):
        models.model_digest(HAIKU)


def test_browser_use_gets_claude_with_thinking_off_low_effort_and_no_temperature():
    pytest.importorskip("browser_use")
    from actors.agents.page_code import chat_model

    llm = chat_model(HAIKU)
    assert type(llm).__name__ == "ChatAnthropic"
    assert llm.thinking == {"type": "disabled"} and llm.output_config == {"effort": "low"}
    assert llm.temperature is None and llm.top_p is None  # the current API refuses them
    assert type(chat_model("qwen3:4b")).__name__ == "ChatOllama"


# --- the accessibility loop -------------------------------------------------------------------
def block(kind: str, **fields):
    return SimpleNamespace(type=kind, **fields)


class StandInClaude:
    """Answers with the replies given, one per call, and keeps what each call was sent."""

    def __init__(self, replies):
        self.replies, self.sent = list(replies), []
        self.messages = self

    async def create(self, **request):
        self.sent.append({**request, "messages": [dict(m) for m in request["messages"]]})
        return self.replies.pop(0)


class StandInMCP:
    def __init__(self):
        self.called = []

    async def call_tool(self, name, arguments):
        self.called.append((name, arguments))
        return SimpleNamespace(content=[SimpleNamespace(text=f"page after {name}")])


def test_the_claude_loop_runs_each_tool_and_stops_when_claude_ends_its_turn():
    pytest.importorskip("mcp")
    from actors.agents import accessibility

    tools = [{"name": "browser_click", "description": "", "input_schema": {"type": "object"}}]
    replies = [
        SimpleNamespace(stop_reason="tool_use", content=[
            block("text", text="Clicking."),
            block("tool_use", id="t1", name="browser_click", input={"ref": "e3"}),
            block("tool_use", id="t2", name="browser_run_code", input={}),  # not offered
        ]),
        SimpleNamespace(stop_reason="end_turn", content=[block("text", text="Paid.")]),
    ]  # fmt: skip
    claude, mcp = StandInClaude(replies), StandInMCP()
    messages = [{"role": "user", "content": "Pay my bill."}]
    done = asyncio.run(accessibility.converse_claude(claude, mcp, tools, messages, HAIKU))
    assert done and mcp.called == [("browser_click", {"ref": "e3"})]
    results = messages[2]["content"]  # both results in one user message, in order
    assert [r["tool_use_id"] for r in results] == ["t1", "t2"]
    assert results[0]["content"] == "page after browser_click" and results[1]["is_error"]
    request = claude.sent[0]
    assert request["thinking"] == {"type": "disabled"}
    assert request["output_config"] == {"effort": "low"} and "temperature" not in request


def test_a_refused_or_cut_off_reply_is_not_a_finished_task():
    pytest.importorskip("mcp")
    from actors.agents import accessibility

    for reason in ("refusal", "max_tokens"):
        claude = StandInClaude([SimpleNamespace(stop_reason=reason, content=[])])
        messages = [{"role": "user", "content": "Pay my bill."}]
        assert not asyncio.run(
            accessibility.converse_claude(claude, StandInMCP(), [], messages, HAIKU)
        )


def test_only_the_last_two_page_views_stay_in_claudes_context():
    pytest.importorskip("mcp")
    from actors.agents import accessibility

    messages = [{"role": "user", "content": "task"}]
    for n in range(4):
        messages.append({"role": "assistant", "content": []})
        messages.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": f"t{n}", "content": f"view {n}"},
        ]})  # fmt: skip
    accessibility.forget_old_results(messages)
    views = [m["content"][0]["content"] for m in messages if isinstance(m["content"], list)
             and m["content"]]  # fmt: skip
    assert views == [accessibility.EARLIER_VIEW] * 2 + ["view 2", "view 3"]


def test_claude_is_offered_only_the_accessibility_tree_tools():
    pytest.importorskip("mcp")
    from actors.agents import accessibility

    listed = [
        SimpleNamespace(
            name="browser_snapshot", description="see", input_schema={"type": "object"}
        ),
        SimpleNamespace(name="browser_take_screenshot", description="", input_schema={}),
        SimpleNamespace(name="browser_evaluate", description="", input_schema={}),
    ]
    assert accessibility.claude_tools(listed) == [
        {"name": "browser_snapshot", "description": "see", "input_schema": {"type": "object"}}
    ]
