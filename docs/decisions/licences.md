# Licences and citations (PLAN 0.11)

- **Checked on:** 2026-12-09.
- **How:** each licence was read from its source of truth, not from memory:
  - code: the **GitHub licence API** (`api.github.com/repos/<repo>/license`);
  - Python packages: **PyPI** (`license_expression`) where GitHub gave no clear answer;
  - models: the **Hugging Face model API**;
  - PaySim: **Kaggle's dataset API**.
- **The brief's rule:** "Cite every dataset and respect its licence." **Verdict: nothing we plan to use blocks us.** Four things carry obligations or need action; they're listed first.

## Needs action or carries obligations

| What | Licence (verified) | What we must do |
|---|---|---|
| **Llama Prompt Guard 2** (86M / 22M) | **Llama 4 Community License** (HF: `other` / `llama4`); **gated, manual approval** | **Request access on Hugging Face now.** Meta approves requests by hand, and PLAN 3.6 needs the model. Credit "Built with Llama" in the README and report; follow Meta's Acceptable Use Policy. |
| **Llama 3.1 8B** (one of our agent models) | **Llama 3.1 Community License** (HF: `llama3.1`); gated on HF, and also served by Ollama | We only run it locally and never redistribute the weights. Credit "Built with Llama" and follow the Acceptable Use Policy. |
| **PaySim dataset** (Kaggle `ealaxi/paysim1`, 494 MB) | **CC BY-SA 4.0** (read from Kaggle's API) | Credit the dataset. **Never commit the raw file.** Publish our derived `paysim_profile.json` under CC BY-SA 4.0 too, with attribution, because share-alike covers adapted material. (The PaySim *simulator* code is GPL-3.0, and we don't use it.) |
| **Visa Trusted Agent Protocol** sample code | **Proprietary** (`other`): Visa's Product Terms, a revocable, limited, non-transferable licence | **Reference only; no code copied** (design p.28). We implement the open standards underneath it (RFC 9421, Web Bot Auth). Never claim Visa certification. |

## Not used

| What | Status |
|---|---|
| **IEEE-CIS Fraud Detection** (Kaggle competition) | The rules page renders only in a browser, so it couldn't be read here. Third-party summaries describe: join the competition to access, research use only, no redistribution of the data or derived data. That would stop judges reproducing our results from the repository, so **we don't use it** (assumption B12). It goes in the report as "considered, not used". |

## Standards and specifications

| What | Licence (verified) | Use |
|---|---|---|
| RFC 9421 HTTP Message Signatures; IETF Web Bot Auth draft | IETF documents, free to implement | Agent request signing (PLAN 1.9) |
| Cloudflare `web-bot-auth` | Apache-2.0 | Reference implementation of Web Bot Auth |
| AP2, Agent Payments Protocol (`google-agentic-commerce/AP2`) | Apache-2.0 | Reference for our mandate format |
| Cedar (`cedar-policy/cedar`) | Apache-2.0 | Option for the mandate rules (PLAN 2.9) |
| Mastercard Agent Pay, NPCI UAP | No code used | Concepts only (per-agent risk, capped delegation) |

## AI models (all run locally through Ollama)

| Model | Licence (verified on Hugging Face) |
|---|---|
| Qwen3-8B, Qwen3-4B | Apache-2.0 |
| Qwen3-VL-8B-Instruct, Qwen3-VL-4B-Instruct | Apache-2.0 |
| Llama 3.1 8B Instruct | Llama 3.1 Community License (see above) |
| Llama Prompt Guard 2 | Llama 4 Community License (see above) |

## Agent frameworks and automation tools

| What | Licence (verified) |
|---|---|
| browser-use | MIT |
| Microsoft Playwright MCP | Apache-2.0 |
| Midscene.js (`web-infra-dev/midscene`) | MIT |
| Ollama; `ollama-python` | MIT; MIT |
| MCP Python SDK | MIT |
| Selenium | Apache-2.0 |
| Playwright for Python | Apache-2.0 |
| httpx | BSD-3-Clause |

## Python libraries

| Library | Licence (verified) |
|---|---|
| LightGBM (now `lightgbm-org/LightGBM`) | MIT |
| InterpretML (EBM) | MIT |
| scikit-learn | BSD-3-Clause |
| MAPIE | BSD-3-Clause |
| ruptures | BSD-2-Clause |
| Apache DataSketches (Python) | Apache-2.0 |
| datasketch (MinHash) | MIT |
| Hypothesis | MPL-2.0. We use it unmodified, as a test tool, so file-level copyleft doesn't touch our code. |
| PyNaCl | Apache-2.0 |
| cryptography | Apache-2.0 OR BSD-3-Clause |
| jsonschema | MIT |
| FastAPI; uvicorn; Jinja2; pydantic | MIT; BSD-3-Clause; BSD-3-Clause; MIT |
| pytest; ruff | MIT; MIT |
| numpy; pandas; matplotlib | BSD-3-Clause (plus small bundled permissive parts); BSD-3-Clause; Matplotlib License (PSF-based, permissive) |
| transformers; PyTorch | Apache-2.0; BSD-3-Clause-style (plus bundled permissive parts) |

All of these are permissive, so we can use them freely with credit. A short credits section goes in the README (PLAN 5.3).

## Mock bank front-end assets (for `bank/FRONTEND_UPGRADE.md`, added 2026-12-09)

| What | Licence (verified) | What we must do |
|---|---|---|
| 6 photos from Unsplash (`bank/app/static/img/`; each listed with its photographer in `img/CREDITS.md`) | **Unsplash License**, read on unsplash.com/license: free to download, copy, modify and distribute, including commercially; attribution not required | Never sell the images unmodified, and never compile them into a competing image service. Use no Unsplash+ photos (a separate, paid licence). We credit the photographers anyway. |
| Phosphor Icons, regular weight (56 SVGs in `bank/app/static/icons/`) | **MIT** (LICENSE in `phosphor-icons/core`, copied as `icons/LICENSE.txt`) | Keep `LICENSE.txt` next to the icons. |
| IBM Plex Sans, weights 400/500/600/700 (official woff2 from npm `@ibm/plex-sans` 2.0.0); IBM Plex Serif 400/500 (npm `@ibm/plex-serif` 2.0.0) and IBM Plex Mono 400 (npm `@ibm/plex-mono` 2.5.0), added 2026-12-10, whose licence files are identical to ours; all in `bank/app/static/fonts/` | **SIL Open Font License 1.1**, Reserved Font Name "Plex" | Keep `OFL-LICENSE.txt` next to the fonts, and never sell the fonts on their own. They are used unmodified. If they are ever subset or edited, the modified font must not use the name "Plex". |

No real bank's logo, banner, photo, name or text is used anywhere: copying them would make the mock bank a look-alike of a real one.

## Citations checked against their sources

| Citation | What we checked | Verdict |
|---|---|---|
| Choudhary, Schmidt, Kenntner, Skhab (TU Munich) and Osswald, Ernstberger (Kontext, Munich), "What Does It Take to Detect an AI Agent? Minimal Feature Sets for Behavioral Detection under Browser Automation", arXiv:2607.26935, 29 Jul 2026, CC BY 4.0 | The design quotes: mouse event rate + teleport-click ratio give 100% agent recall at every evasion level, macro-F1 0.926; five features reach about 0.991 | **Accurate.** The paper says the two features "jointly give 100% observed agent recall at every evasion level" across **five** evasion levels; that pair's "held-out test macro-F1 of 0.926 and agent precision of 0.994"; and "five features lift macro-F1 to 0.991". |
| RBI/2024-25/99, 30 Dec 2024, beneficiary account name look-up for RTGS and NEFT | Design: banks to offer it by 1 Apr 2025, fetched from core banking by account number and IFSC | **Accurate.** |
| RBI Authentication Mechanisms for Digital Payment Transactions Directions, 2025 | Design: risk-based checks on behavioural and contextual factors, effective 1 Apr 2026 | **Accurate.** Issued 25 Sep 2025, in force from 1 Apr 2026; at least two factors, and issuers may add risk-based checks. |
| UPI volume FY2024-25: 18,586.60 crore transactions, ₹260.56 lakh crore | PIB Release ID 2286608 (MoF, Lok Sabha reply, 20 Jul 2026) | **Primary source confirmed**, read on pib.gov.in |
| Cyber-fraud amount and complaints: 2024: ₹22,848 crore / 19,18,835; 2025: ₹22,495 crore / 24,02,579 | PIB "Cybercrime Reporting and Investigation" (MHA, Rajya Sabha reply, 11 Feb 2026) | **Primary source confirmed.** This **corrected** our exposure figure ([exposure-values.md](exposure-values.md)). |
| UPI fraud FY2024-25: 12.64 lakh incidents, ₹981 crore | Lok Sabha Unstarred Q. 2481, 15 Dec 2025 | **Primary source identified**, but the e-library didn't respond from our network. **Open it once in a browser to confirm** ([fraud-prevalence.md](fraud-prevalence.md)). |
| PaySim: Lopez-Rojas, Elmir & Axelsson, "PaySim: A financial mobile money simulator for fraud detection", EMSS 2016 | Kaggle lists the creator as Edgar Lopez-Rojas, with this paper as the citation | **Accurate.** |
