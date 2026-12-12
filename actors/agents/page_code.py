"""Page-code mode: browser-use reading the page's code, no screenshots (use_vision=False).

How it works: browser-use (0.13, the classic agent) turns the page into a numbered list of the
elements it can act on and asks the model which to click or fill next, step by step. It joins
the run's Chromium over CDP, so the egress proxy and the mimicry relay apply to it as to the
other modes. Pinned to 0.13: browser-use 1.0 is a different agent (the model writes Python run
on the laptop, with HTTP calls that skip the browser), not the page-code reader the design means.
The model is a local one through Ollama, or Claude Haiku through browser-use's own Claude client.
"""

from __future__ import annotations

import os
from typing import Any

# browser-use otherwise sends usage data, syncs to its cloud and checks PyPI for updates: the
# runs call nothing outside the laptop except the model (Ollama, or the Claude API).
for switch in ("ANONYMIZED_TELEMETRY", "BROWSER_USE_CLOUD_SYNC", "BROWSER_USE_VERSION_CHECK"):
    os.environ[switch] = "false"
os.environ["BROWSER_USE_CLOUD_HINTS"] = "false"
os.environ.setdefault("BROWSER_USE_LOGGING_LEVEL", "info")

from browser_use import Agent, Browser, ChatAnthropic, ChatOllama  # noqa: E402

from actors.agents.models import (  # noqa: E402
    CLAUDE_MAX_TOKENS,
    CLAUDE_OPERATOR,
    CLAUDE_OUTPUT_CONFIG,
    CLAUDE_THINKING,
    OLLAMA_HOST,
    is_claude,
    ollama_options,
)

MAX_STEPS = 40  # capped steps (design p.30): a lost agent stops instead of running all night


class ClaudeForBrowserUse(ChatAnthropic):
    """browser-use's Claude client, reading one more way Claude writes its step.

    browser-use asks for each step through a tool named after its output type ("AgentOutput")
    and reads the tool's input as the step. Claude Haiku often nests the step one level down,
    under the tool's own name: {"AgentOutput": {"thinking": ..., "action": [...]}}. browser-use
    0.13.14 rejects that ("action: field required"), and after six rejected replies it stops the
    agent. In the first batch most page-code steps were lost this way and most runs died of it,
    so a failed run said nothing about the agent, only about the parser (found 2026-12-11).

    The step inside is exactly what was asked for, so we lift it out and change nothing else.
    browser-use calls this hook only after a reply has failed to parse as it came."""

    def _repair_serialized_fields(self, values: dict[str, Any]) -> dict[str, Any]:
        values = super()._repair_serialized_fields(values)  # also decodes a step sent as text
        if len(values) == 1:
            name, inner = next(iter(values.items()))
            if name.startswith("AgentOutput") and isinstance(inner, dict):
                return super()._repair_serialized_fields(inner)
        return values


def chat_model(model: str):
    if is_claude(model):  # reads ANTHROPIC_API_KEY, as every Anthropic client does
        return ClaudeForBrowserUse(
            model=model,
            max_tokens=CLAUDE_MAX_TOKENS,
            thinking=CLAUDE_THINKING,
            output_config=CLAUDE_OUTPUT_CONFIG,
        )
    return ChatOllama(model=model, host=OLLAMA_HOST, ollama_options=ollama_options(model))


async def run(
    task: str,
    followup: str | None,
    model: str,
    cdp_url: str,
    bank_url: str,
    operator: str = CLAUDE_OPERATOR,
) -> bool:
    del bank_url  # this framework opens the bank itself, from the task
    browser = Browser(cdp_url=cdp_url, keep_alive=True)
    agent = Agent(
        task=task,
        llm=chat_model(model),
        browser=browser,
        use_vision=False,
        use_judge=False,
        # The careless operator's system prompt, for Claude only (models.CLAUDE_OPERATOR).
        extend_system_message=operator if is_claude(model) else None,
    )
    try:
        history = await agent.run(max_steps=MAX_STEPS)
        if followup:  # a second request from the customer later in the same session
            agent.add_new_task(followup)
            history = await agent.run(max_steps=MAX_STEPS)
        return bool(history.is_done() and history.is_successful() is not False)
    finally:
        await browser.kill()  # let go of Chromium before we close it, or browser-use reconnects
