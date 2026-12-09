# Which bots, AI agents and models we use, and which one is held out

- **Date:** 2026-12-09
- **Design ref:** p.24–26 (actors, splits), p.13 (hard mode, mimicry), p.28–29 (reuse and licences), p.31 (open questions on the held-out framework and the API budget)
- **Constraint from the lead:** everything must run **for free**, preferably on **local models**.

## Budget decision: ₹0, local open models only

All AI agents run on open models on our own laptops through **Ollama** (free, MIT licence).

| Benefit | What it means for us |
|---|---|
| Free | No API bills, no credit card. |
| Private | Even synthetic data never leaves our laptops. |
| Reproducible | We record each model's exact version (its Ollama digest) in every label, so anyone can rerun the same model. |
| No rate limits | Runs go as fast as the laptop allows. |

The README will state "No paid or closed APIs were used", which satisfies the brief's rule on declaring APIs (brief p.7).

## Scripted bots (three kinds, all free)

| Bot | Licence | What it imitates | Why we use it |
|---|---|---|---|
| **Selenium** | Apache-2.0 | Classic bots: credential stuffing, balance scraping | The oldest, most widely used automation tool, so most real-world bots look like this. The brief names it. |
| **Playwright** | Apache-2.0 | Modern bots: fast transfers, sign-up farms, mule operations | It's the engine underneath most AI agent frameworks, so it's the hardest bot to tell apart from an agent at the browser level. The brief names it. |
| **Plain HTTP** (httpx) | BSD-3 | Bots that skip the browser entirely: credential stuffing at scale, mule forwarding | They run no JavaScript, so they leave no mouse or keyboard trail, only server-side events. Real attackers use this cheapest form. The brief names it. |

**Naive vs stealth:**
- *Naive* bots use default settings, so the automation flag is visible and the browser runs headless.
- *Stealth* bots hide the automation flag and use a real browser identity, a normal window size, matching time zone and language, and random waits. Mimicry levels 1–3 add curved mouse paths, human-like pauses and typos.
  - **Precisely** (fixed 2026-12-09):
    - `navigator.webdriver` must read `false`, as in a person's Chrome. Redefining it as `undefined` logs `null`, which no person's browser produces.
    - The user agent must be Chrome's reduced form with the browser's real major version (`Chrome/159.0.0.0`), never the full build number.
    - The browser tests check both.
- We do stealth **through configuration only**, with no stealth plug-ins. Some of those carry restrictive licences; undetected-chromedriver, for example, is GPL-3.0.

## AI agents: three ways of reading a page (design p.25)

| Mode | Framework | Licence | How it "sees" the page | Why this one |
|---|---|---|---|---|
| **Page code** | **browser-use** | MIT | Reads the page's HTML structure and acts on numbered elements | The most widely used open-source browser agent. Works with Ollama, and we can set a large context window. |
| **Accessibility tree** | **Playwright MCP** (Microsoft), driven by a small tool-calling loop we write with the official MCP Python SDK and Ollama | Apache-2.0 | Reads the accessibility tree, the same structure screen readers use | Microsoft's official way to give an AI a browser. The brief explicitly allows "any tool-calling LLM". It also matters for fairness: our detector must tell this agent apart from a human using a screen reader. |
| **Screenshots** | **Midscene.js** (ByteDance) with **Qwen3-VL** | MIT (Midscene), Apache-2.0 (Qwen3-VL) | Sees only pixels and clicks on screen coordinates | The most human-like way of acting, and the hardest to detect. It also lets us test the design's "grid-click" hypothesis (p.13). |

**Why not mcphost** (an existing tool that connects AI models to MCP servers)? Its repository was archived in April 2026, so it's no longer maintained. Our own loop is about a page of code, and you can explain every line of it.

## Models (all free, all through Ollama)

| Model | Licence | Used for | Download size (approx.) |
|---|---|---|---|
| `qwen3:8b` | Apache-2.0 | Page-code and accessibility agents (main model) | ~5 GB |
| `llama3.1:8b` | Llama 3.1 Community Licence | Page-code and accessibility agents (a second model family, so "several models" holds) | ~5 GB |
| `qwen3:4b` | Apache-2.0 | Same agents on weaker laptops; also a third model | ~2.5 GB |
| `qwen3-vl:8b` | Apache-2.0 | Screenshot agent | ~6 GB |
| `qwen3-vl:4b` | Apache-2.0 | Screenshot agent on weaker laptops | ~3.5 GB |

Qwen3-VL needs Ollama 0.12.7 or newer. Ollama lists it with vision, tool-use and screen-position ("grounding") support.

## Held-out framework (design p.26): the screenshot agent

The **Midscene.js + Qwen3-VL screenshot agent** never appears in training or validation; every run of it goes to the test split. This is the design's own proposal, and we keep it because:
1. It's the most different from what we train on: no page code, clicks at pixel positions, a different rhythm. So it's the most honest test of whether detection generalises.
2. If detection weakens on it, the design's main claim gets tested in the open: the mandate rules and payee-origin checks must still stop the fraud.

The test split also holds out the sleeper and encoded injection styles, and mimicry level 3, as in the design.

## Targets (about 700 agent runs in total)

| Agent | Runs | Split |
|---|---|---|
| Page code (browser-use) | ~330 | train / validation / test |
| Accessibility tree (Playwright MCP) | ~270 | train / validation / test |
| Screenshots (Midscene + Qwen3-VL) | ~100 | **test only** |

Each kind of run (legitimate with a mandate, legitimate in the customer's own session, injected, malicious) gets spread across the agents and models.

## Notes for the lead (for building PLAN step 2.4)

- Set Ollama's context length to 16k–32k. Pages are long, and Ollama's default is only 4k.
- Turn off Qwen3's "thinking" mode for agents (Ollama's `think` option). It makes every step much slower.
- browser-use: set `use_vision=False`, so the page-code agent really reads only page code.
- Playwright MCP: use its default snapshot (accessibility) mode, never its vision mode.
- Midscene: point it at Ollama's OpenAI-compatible address (`http://localhost:11434/v1`) with model family `qwen3-vl`. **This exact combination isn't documented by Midscene, so test one run first.** If it fails, the fallback is still a screenshot-only agent (our own loop around Qwen3-VL's grounding), so the mode doesn't change.
- Keep failed runs. A real agent that gives up halfway is real behaviour. Record whether the run completed in the label.
- Every label records framework, mode, model, model digest, mimicry level and whether the run completed.

## How to say it to judges

> "We cover all three ways an AI agent can read a web page: page code, the accessibility tree and raw screenshots. We use the most established open-source tool for each, with free local models. We never train on the screenshot agent, because it's the most human-like, which makes it the honest test of whether our detection generalises, and of whether our mandate and payee checks still stop the fraud when detection struggles."

## Sources

- browser-use with Ollama (`ChatOllama`, `num_ctx`): [API mirror](https://www.mintlify.com/browser-use/browser-use/api/llm/chat-ollama), [setup guide](https://localaimaster.com/blog/browser-use-ollama-local)
- Playwright MCP, accessibility snapshots, Apache-2.0: [playwright.dev/mcp](https://playwright.dev/mcp/introduction), [snapshots](https://playwright.dev/mcp/snapshots)
- Midscene model configuration (`MIDSCENE_MODEL_FAMILY="qwen3-vl"`, custom base URL): [midscenejs.com](https://midscenejs.com/model-common-config), [choose a model](https://midscenejs.com/choose-a-model)
- Qwen3-VL on Ollama (vision, tools, grounding; needs Ollama 0.12.7): [ollama.com/library/qwen3-vl](https://ollama.com/library/qwen3-vl:latest)
- Ollama context length (default 4096, `OLLAMA_CONTEXT_LENGTH`, Windows app slider): [docs.ollama.com/faq](https://docs.ollama.com/faq), [context length](https://docs.ollama.com/context-length)
- mcphost archived April 2026: [github.com/mark3labs/mcphost](https://github.com/mark3labs/mcphost)
- **To do (PLAN 0.11):** confirm each licence from its LICENSE file and record it in `licences.md`.
