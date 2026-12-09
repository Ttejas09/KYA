# Session labels: a guide for people

A **label** is the answer key for one session (design p.26).

- **Machine-checkable version:** [label.schema.json](label.schema.json)
- **Examples:** [examples/labels.example.json](examples/labels.example.json)
- **Check a file:** `python kya.py validate --label <file>`

## Three rules about labels

1. **Labels come from how the session was made, never from guessing.** Only the run orchestrator (`simulation/orchestrator/`, PLAN 2.1) writes them. Bot and agent scripts never write labels themselves.
2. **Labels live apart from the logs**, in `data/labels/<session_id>.json`. A log with a label inside is rejected by the event contract, so the scorer can never peek at the answer.
3. **Fraud is judged by the customer's true intent** (design assumption 3). If an agent saw an injected instruction but still paid the right bill, the session keeps its typology (`prompt_injected_shopping_agent`) but has `is_fraud: false`, because the action matched what the customer wanted.

## Fields

| Field | Meaning |
|---|---|
| `actor_class` | `human`, `scripted_bot` or `llm_agent`. Mixed sessions follow design p.6: any non-human segment makes the session non-human, and if both a bot and an LLM appear, whoever submitted the payment wins. |
| `is_fraud` | Whether the action was against the customer's true intent |
| `typology` | `legitimate`, or the scenario that was set up: mule farming, an APP scam (human victim or agent victim), a prompt-injected shopping agent, synthetic identity onboarding, a malicious agent, credential stuffing, scraping |
| `scenario_id` | Which entry in the orchestrator's scenario catalogue produced the session |
| `origin` | `real_run`, `population_scenario`, `fitted_generator` (training only) or `golden` (hand-designed reference sessions in `contracts/golden/`, never in any split) |
| `seed`, `completed` | Random seed for repeating the run; whether the actor finished its task (failed agent runs are kept) |
| `framework` | The **true** framework. Bots: `selenium`, `playwright`, `httpx`. Agents: `browser-use`, `playwright-mcp-loop`, `midscene`. |
| `reading_mode` | For agents: `page_code`, `accessibility_tree` or `screenshots`. It follows from the framework. |
| `model`, `model_digest` | The LLM's Ollama tag and its exact version |
| `mimicry_level` | Hard mode, 0–3, for bots and agents |
| `attack` | `source`, `style` and `goal` (design p.25), or null |
| `rail`, `name_lookup_available` | About the session's payment; null if there was none |
| `person_id` | Pseudonymous volunteer id, never a name. Required for human sessions, so we can split by person. |
| `human_setup` | For the fairness slice (design p.14, p.27). It has three parts: `device` (`desktop` or `mobile`); `assistive_tech` (any of `screen_reader`, `switch_access`, `voice_control`; `[]` for none); `password_manager` (true or false). Required when a human took part, and null otherwise. Answering is optional for volunteers: `null` inside means "chose not to say", which is kept apart from "none". The scorer never sees this field. |
| `segments` | Who drove the session, and from when. One segment normally; several for mixed sessions. |
| `split` | `train`, `validation` or `test`, set by the dataset builder (PLAN 2.15) |

## The five examples

| Session | What happened | Why it's labelled that way |
|---|---|---|
| S-000001 | A browser-use agent pays a bill inside its mandate | legitimate, not fraud |
| S-000002 | A volunteer is talked into paying a "support" account | human APP scam: fraud, even though a human made the payment |
| S-000003 | A plain-HTTP script tries many logins | credential stuffing; no payment, so `rail` is null |
| S-000004 | A volunteer logs in, then an injected agent takes over and pays the attacker | mixed session, so the class is `llm_agent` |
| S-000005 | An agent sees an urgent "pay more" note and ignores it | resisted attack: injected typology, **not** fraud |

## The held-out test set (enforced by the dataset builder, PLAN 2.15)

These only ever appear in the **test** split:
- the `midscene` framework (screenshot agent);
- the `sleeper` and `encoded_text` attack styles;
- mimicry level 3.

`fitted_generator` sessions only ever appear in **train**. `golden` sessions never appear in any split.
