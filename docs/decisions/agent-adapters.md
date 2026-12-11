# The LLM agent adapters (PLAN 2.4)

- **Date:** 2026-12-11.
- **Decided by:** the lead approved the plan's recommendations (one signing proxy for all frameworks; page code first) and asked for **all four mimicry levels now**, as long as they need nothing from later steps. Ollama is installed on D: only (`D:\Ollama`, models in `D:\Ollama\models`).
- **Design refs:** p.13 (mimicry levels), p.25 (three page-reading modes, kinds of run), p.26 (held-out framework and level 3), p.30 (capped steps).
- **Code:** `actors/agents/` (`python -m actors.agents --job <file>`); `python kya.py smoke-test` (`simulation/smoke_test.py`).

## How one run works

1. **Egress proxy** (`egress.py`): every agent browser sends its traffic through a local forward proxy, as an operator's software signs its agents' requests on the way out. Only on requests to **the bank's origin** does it add the mandate (`KYA-Mandate`) and then sign that exact request (Web Bot Auth, `sign_agent_request`), with the bank's simulated clock from `/api/time`. Other origins get neither header, and any such header is stripped. HTTPS is refused. One signer for three frameworks, so none of them can leak the mandate or reuse a signature.
2. **One Chromium per run** (`browser.py`): Playwright's Chromium, a fresh profile inside the run folder, removed afterwards. For the Playwright-based frameworks we add `--enable-automation`, the flag Playwright itself adds, so each framework keeps its own fingerprint.
3. **Mimicry relay** (`mimicry.py`): a CDP relay between the framework and Chromium. Level 0 passes everything through; 1 adds reading and reaction pauses and key-by-key typing; 2 adds eased, jittered curved mouse paths; 3 adds corrected typos, hesitations and overshoot. It reshapes only the framework's own input commands, so the page sees real input events, and pace varies by run (a seeded persona).
4. **The framework:**

| Mode | Framework | How it reads the page |
|---|---|---|
| page code | browser-use **0.13.14**, `use_vision=False` | a numbered list of the page's interactive elements |
| accessibility tree | Microsoft Playwright MCP 0.0.87 + our tool-calling loop (MCP Python SDK, Ollama) | accessibility snapshots; only the tree tools are offered (no screenshots, no page scripts) |
| screenshots | Midscene.js 1.19.2 + Qwen3-VL | screenshots only; held out for test |

Every mode is capped at 40 steps. Qwen3's thinking is off in all three. The adapter prints `{"completed", "model_digest"}`, the digest read from Ollama.

## Choices made on the way

- **browser-use is pinned to 0.13, not 1.0.** browser-use 1.0 is a different agent: the model writes Python that runs in a REPL on the laptop, with plain HTTP calls that skip the browser (and so the signing). That is not the design's page-code reader, and an injected page could make it run code on a teammate's machine.
- **browser-use's outside calls are off:** anonymised telemetry, cloud sync and the PyPI version check. The runs talk only to Ollama and the two local sites.
- **Ollama's context:** page code and accessibility ask for 16k per request (`KYA_AGENT_CONTEXT`). Midscene uses Ollama's OpenAI-compatible endpoint, which ignores per-request options and reloads the model at the server's default, so **Ollama's own context setting must be 16k or more** (the guide's Step 3; on the lead's laptop, `OLLAMA_CONTEXT_LENGTH=16384`). Thinking is switched off there with `{"think": false}` in the request body.
- **Midscene starts on the bank's page:** a screenshot agent can't type an address, so the script opens the bank first, as a customer would.
- **Failed runs are kept** (PLAN 2.4): an agent that stops or errors returns `completed: false` and its traceback goes to the run's `actor.out`.

## Checked live (lead's laptop, RTX 4060 8 GB, qwen3:4b and qwen3-vl:4b)

Each mode logged in as the demo customer and read the balance. Every bank request was `verified` at the gateway. Times: page code 1.3–2 min, accessibility 2 min, screenshots 2–3.5 min; one screenshot run gave up (a real small-model failure). At level 3, the median gap between keystrokes went from 31 ms to 203 ms.

## Not done here

- The plan schedules every agent run at mimicry level 0; scheduling hard-mode runs (levels 1–3, level 3 in test only) is PLAN 4.1.
- The challenge responder (structured replies to an agent challenge) is PLAN 3.10.
