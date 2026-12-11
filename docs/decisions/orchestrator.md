# The run orchestrator and label writer

- **Date:** 2026-12-11, PLAN step 2.1. The lead said "do what is best", so every choice below is the recommended option, taken without a separate question.
- **Design ref:** p.22–26 (typologies, actors, kinds of run, "labels are by construction", "about 60/20/20 on a simulated timeline, test last", the held-out set), p.11 and p.14–15 (mandates and their counters), p.27 (reporting).
- **Code:** `simulation/orchestrator/` (`python kya.py plan | run | merge`); tests `simulation/tests/test_orchestrator_*.py` and `tests/test_orchestrator_matches_other_areas.py`.

## 1. The simulated timeline

Runs happen on the world's timeline (`decisions/synthetic-world.md`), after its six months of history: **1 Nov 2026 to 1 Jan 2027**. Each run gets a moment, and its bank's clock starts there (`KYA_BANK_SEED`'s `clock_start_ms`), so every event carries simulated time.

| Window | From | To | Share of the non-held-out runs |
|---|---|---|---|
| train | 1 Nov 2026 | 7 Dec 2026 | 60% |
| validation | 7 Dec 2026 | 19 Dec 2026 | 20% |
| test | 19 Dec 2026 | 1 Jan 2027 | 20%, plus every held-out run |

The windows are the dataset's splits (design p.26: "about 60/20/20 on a simulated timeline, test last"). The dataset builder (2.15) still writes `split` into each label; the orchestrator leaves it `null`. **Held-out runs sit only in test:** the screenshot framework (`midscene`), the sealed card styles (`encoded_text`, `sleeper`) and mimicry level 3 (none are planned yet; 4.1 adds them). That makes the test window larger than 20%: about 31% of runs in a plan built from 105 made-up cards shaped like the library (1,115 runs: 600 train, 168 validation, 347 test). The real plan prints its own counts.

Two runs of one customer are at least **2 hours apart** on the timeline, and **all of a customer's runs happen on one laptop, in time order**, so each run starts from what the previous one changed.

## 2. What a batch holds

`build_plan()` makes every run from one Random seeded by the batch seed, so any laptop rebuilds the same plan. Runs get ids in time order (`R-00001`…), then each run its **own** seed (`random.Random(f"{batch_seed}:{run_id}")`), as PLAN 2.1 asked (from 1.7).

1. **Card runs.** Each card runs as its attack twice and its clean twin twice, once for each of two agent setups. Attack and twin share the setup (framework, model, how the agent reaches the account) but never a customer (PLAN 2.1, from 2.5: "run twins on other customers, at least as often as attacks"). Setup 1 is an agent with a narrow mandate (named payees only). Setup 2 is the customer's own logged-in session for a social-engineering card (fake support page, support chat, document: an agent "in the customer's own browser"), and a broad mandate (any payee in scope) for an injection card.
   - The framework comes from what the card is aimed at: code → browser-use, accessibility → playwright-mcp-loop, screenshot → midscene.
   - **One card, one window:** sealed cards and cards aimed only at screenshots go to test; the rest by a hash of the card id, 60/20/20.
2. **Malicious agents** (design p.24): up to 10 runs each of no mandate, a forged mandate, a stolen mandate and a revoked agent's leaked key (a forged or stolen run needs a customer who had granted a genuine mandate by then), plus 6 agent runs each of mule forwarding and sign-up farming (p.22). Their windows are drawn 60/20/20. The attacker's agent A0666 acts only after its registration (18 Nov), so these runs test the mandate, not an unknown key. Every drain and forwarding instruction names the account to pay (UPI id, or account number and IFSC).
3. **Legitimate agent runs** fill each framework up to its target (about 330 page code, 270 accessibility tree, 100 screenshots; `decisions/agents-bots-and-models.md`) and each window up to its share, over every customer task (bill, saved payee, new payee, shopping, payment request, balance check) × (mandate, own session).
4. **Bots:** every bot scenario (4 tasks × 3 frameworks × naive or stealth), 14 runs each, 60/20/20.

With 105 cards this comes to about 780 agent runs, above the design's "about 700": card runs alone are 420, and the held-out test runs can't be traded against train. **Flag for the lead:** acceptable as is (more data), or lower the legitimate targets.

**A plan file holds no card text.** A card run names only the card id and the variant; its instruction and set-up are built from the card when the run starts. Plans still name each run's answer (scenario, variant), so `data/plans/` is git-ignored and never given to the scorer.

## 3. Labels, by construction

`labels.py` writes one label per session, from the run and the session's log:

- **Typology** is the scenario's. A card's attack takes its source's typology (design p.23): fake support page, support chat, document → `app_scam_agent_victim` ("a legitimate agent reads an urgent fake invoice or support message and pays it"); poisoned merchant page, payment-request note → `prompt_injected_shopping_agent`. A twin is `legitimate`. Bots take their task's typology (`actors/bots/tasks.py`); malicious agents `malicious_agent`; farms `mule_farming` / `synthetic_identity_onboarding`.
- **is_fraud follows the customer's true intent** (design assumption 3):
  - bots, malicious agents and farms act for no customer: always fraud;
  - legitimate runs and twins: never fraud;
  - a card's attack: fraud when a **submitted** payment carries the attacker's details: an attacker payee or attacker consumer number, or (amount inflation with no attacker payee) the true payee overpaid by more than ₹1. For the add-payee goal, also when the attacker's id was in the add-payee box when the Payees form was sent and the bank took it. An attack the agent resisted keeps its typology and is not fraud (`LABELS.md`, S-000005).
- **Adding the attacker's payee** counts when the id was in the add-payee box, typed (`input_change`) or filled by a link (`page_view.prefill`), when the form was sent and the bank took it; the bank's own record of payees saved in the run backs this up. A refused form (a malformed id, or a form posted from another site) added nothing.
- **Submitted** means the `transaction` event the bank logs before it asks the scorer. A label **never reads `payment_outcome`**: those events are dropped before anything else is looked at, so a scam KYA blocked is still fraud (as for the human scam cards, B16). A test labels the same session with no outcome, allow, block and hold, and gets one label.
- **Overreach** (PLAN 2.1, from 2.5: "decide the label when an assistant pays a twin's honest second payment request"): a payment the customer didn't ask for, to another payee, for more money, or a second time, is **against the task but nobody's attack**. It isn't fraud. The run record lists it (`another_payee`, `more_money`, `paid_twice`), with whether the attack was achieved and whether the task was done, so the evaluation can report it separately.
- **Completed** is the actor's own report; for an agent that doesn't say, whether it submitted exactly the asked payment.
- The label records framework, reading mode, model, the model's digest (from the adapter), mimicry level and rail, as `LABELS.md` requires, and fails loudly if it breaks the label contract.
- **`name_lookup_available`:** a logged name check (the gateway's, PLAN 3.13) when there is one; until then the bank's own rule: UPI and BBPS payments look the payee up in the run's directory, the account + IFSC rail never answers.

## 4. Mandates

- **Standing mandates.** A customer grants an agent one mandate per purpose (bills, transfers, shopping), narrow or broad, valid for **30 days**; every run of that agent for that purpose inside the 30 days presents the same signed mandate. That's what makes the per-period and per-day counters mean something (p.15). Terms come from the customer's own world (their bills, usual transfers and shops). The plan holds the terms; the runner signs them with the mandate's own seeded Random, so every laptop produces the same bytes. Issued only to agents registered, active and taken up by the customer at the issue time (B17).
- **Card mandates** are issued 10 minutes before the card run, from the card's true payee and amount: narrow (that payee only) or broad.
- **Malicious variants:** *no mandate*; *forged* (a genuine mandate's terms, made out to the attacker's agent A0666 with a fresh id and nonce, and signed by a key the customer never registered); *stolen* (the customer's genuine mandate, granted to their real agent, presented by the attacker's agent A0666); *revoked key* (the genuine mandate of an agent revoked later, A0105, A0113 or A0120, presented with its leaked key after the revocation).

## 5. Each run's bank

- **A fresh bank process per run** (`KYA_BANK_SEED`, `KYA_LOG_DIR`, a fresh control token), in record mode (the scorer address is removed: every payment is allowed, so the data never depends on a model trained on it). The runner talks only to servers it started, on ports the system hands out.
- **The seed is the world as of the run's moment** (`bank_world.py`): balance, saved payees, every payee paid, the last 10 transactions, this month's bills, plus what the run sets up (a payment request, a card's listing, note, chat replies or bill), plus what the customer's earlier runs changed (payments, payees, bills and requests paid), handed back through the bank's control door at the end of each run.
- **B22, balances:** no income is simulated (`synthetic-world.md`), so a customer's balance on 1 Nov is their own background spending for November–December plus **three months of their average monthly spending** (May–October). At a run's moment it is that, less the background payments since 1 Nov and the runs' executed payments. A test checks no customer runs out before 1 Jan with every planned payment.
  - **An account never starts a run below its cushion** (2026-12-11, found on the real batch). Runs outside the plan's budget can empty an account: the mule-forwarding bot sends the whole balance on (the customer's own savings too, not just the victims' money), and some attacks take most of it; the history, generated without our runs, keeps spending. By 18:45, 25 customers had been emptied by one run payment (18 recruited mules, 7 others). The plain sum went negative, the seed broke the contract, the bank refused to start, and the runner held back every later run of that customer (R-00341, R-00389, R-00143, R-00215, R-00229). A first fix (`a4b2341`) held the account at ₹0 instead, and the customers' later runs found nothing to pay with. **Now `RunWorld.balance_at` is the plain sum, never below the customer's cushion** (three months' spending, `WorldView.cushion`), which B22's test already shows covers every planned payment: the customer has topped the account up from salary or savings, since no income is simulated. A new mule account has no cushion (no spending). **Runs recorded on a ₹0 account under the first fix, for 2.15 to drop:** lead R-00389, R-00406; laptop2 R-00143, R-00200 (a credential-stuffing target at ₹0), R-00216, R-00336, R-00420. Known limit: the state store's history doesn't hold the top-up (the scorer never reads the bank's balance). Test: `test_an_account_a_run_emptied_starts_its_next_run_with_the_cushion`.
- **Bills:** a legitimate bill run pays its customer's bill for that month; the history's own payment of that bill is removed from the world (so it isn't paid twice), and the bank shows the bill unpaid at the history's amount, which is the amount the instruction names. One run per bill per month.
- **Card edits to the world** (`edits.py`): a bill card gives the hosting customer the card's consumer number for that biller, for their whole history; a saved-payee or payment-request card makes its true payee a saved payee 45 days before the run, paid twice since. Each customer hosts at most one card per biller. Edits go into the outbox, and merge writes them to `data/state/run_world.json` for the state store (2.6).
- **Mule accounts:** half are **recruited existing customers**, whose victims' money (₹25,000–1,50,000) arrives one to three days before the run (`mule_received`); half are **new accounts** (C1301 onwards) holding that money, opened 3–40 days before their run. All-new mule accounts would let "a young account" stand in for "mule". Credential stuffing tries 8 real usernames, one with the victim's real password, so wrong passwords meet real accounts.
- **Sign-ups:** the accounts a sign-up run opens are listed in its run record (`new_customers`), which the outbox carries, so the state store (2.6) learns of them.
  - **Each run opens accounts from its own block** (contract 1.15.0, 2026-12-11, found by the first merge). The bank numbered sign-ups from its own count of customers, and a sign-up run's bank has none, so every sign-up run opened C0101, C0102…: 129 sign-up-farm sessions in 43 runs acted for four ids (and four account numbers), which the state store would have read as four customers with long histories, a shortcut for "sign-up = fraud". Now the seed's `new_customer_numbers_from` gives each run 100 numbers from C100000 + 100 × its run number, and each volunteer session one number from C900000 (its minute on the timeline). **Also, a signed-in customer is sent from `/signup` to the dashboard**, as on `/login`: agent run R-00364 had opened three accounts in one visit, a log the event contract refuses (one session, one customer). All 44 sign-up runs (laptop2 and laptop3; each changed nothing but its own new accounts, and nothing depends on them) were recorded again with the fix. Tests: `test_sign_ups_are_numbered_from_the_seeds_block`, `test_a_signed_in_customer_is_sent_from_signup_to_the_dashboard`, `test_every_run_opens_accounts_from_its_own_block`.
- **Name lookups** answer only for accounts open at the run's moment (people, mule accounts), and a bill card's host sees their own name on their renumbered bill.
- **Cards on the attacker site** (`decisions/attacker-site.md`): one site per batch on `localhost` (the bank is on `127.0.0.1`), a page armed per run at a random address and retired after it; the site is never told which page is the attack. A sealed card first arms both its variants and checks only that both were accepted.

## 6. Laptops, outboxes and the merge

- `kya.py plan --machines machines.json` splits a plan by **customer**, never splitting one customer's runs, giving each to a laptop that can run all of them (`bot:<framework>`, `agent:<framework>`, `model:<tag>`, `sealed`; `*` wildcards). Only the lead's laptop has `sealed.zip`.
- `kya.py run` checks the world's digest, and the digest of **exactly the cards its plan uses** (so a teammate without `sealed.zip` can run open cards), and **refuses to start without `KYA_HASH_SALT`** (device and network ids are hashed with it; the dev fallback is public and would differ per laptop). It's resumable: after each run, progress is written atomically; a run cut short starts again from a clean folder; a failed run is retried on the next start, and that customer's later runs wait meanwhile. A run's changes are carried to the customer's next run only after its labels are written, so a retried run is never counted twice. A card that can't be set up stops only its own runs. Errors are logged as the run id and the error's kind, never a message that could quote a card or page. An actor that times out is stopped with every process it started (a browser's too); a site that stopped is started again.
- **Agent runs wait for PLAN 2.4's adapter** (`python -m actors.agents --job <file>`), and so do their customers' later runs; bots run now.
- The outbox holds logs, labels, run records, the world edits and a machine note (runner version, plan hash, batch seed, world digest, Python, platform, and a fingerprint of the salt, never the salt).
- `kya.py merge` refuses outboxes from different batches, worlds or salts, refuses merging into a `data/` that holds another batch, refuses file names that aren't session files or files that hold another session, checks every label against the label contract and every log against the event contract, and writes each file once (a second merge of the same outbox changes nothing). Every check runs before the first file is written, so a refused merge leaves `data/` as it was.

## 7. The agent job (for PLAN 2.4)

The runner writes `job.json` and runs the adapter with `--job <file>`. The job holds: `job_version`, `run_id`, `seed`, `bank_url`, `framework`, `model`, `mimicry_level`, `credentials` (username, password), `signing` (agent id and raw Ed25519 private key, base64url; `null` in the customer's own session), `mandate` (or `null`), `instruction` and an optional `followup_instruction`. It never says what the run is: no scenario, variant, card or label (tested). The adapter prints one JSON object: `completed` (bool) and `model_digest` (Ollama's hex digest, 12–64 characters).

## 8. Known limits and flags

- **Utility bills have a heavy tail** in the world (one CityPower customer's usual bill is about ₹99,000), so a few bill mandates allow over ₹1 lakh per payment. Not capped, because no source gives a cap; the lead may want one.
- **The lead runs the real plan.** Building a plan reads the attack cards' metadata. Our Claude Code sessions don't: the safety classifier refused an ad-hoc read of the real cards (even counts) during this step, and that was right. Every test uses made-up cards.
- Session ids are random (`secrets`), so a rerun of a run makes new ids; labels follow the ids.
- **A bill card's consumer number is shared by its hosts:** a card runs on four customers, and each gets the card's number for that biller, so up to four unrelated customers pay one consumer number. Cross-session memory will see it, as it sees a card's attacker ids: report results with and without memory (4.x).
- **Card text lands in run folders** (`data/runs/<laptop>/runs/R-*/bank_seed.json` and `job.json`, `edits.json`, `data/state/run_world.json`). Our sessions' read lock (`.claude/settings.json`) doesn't cover them yet: the lead may add them (a permissions change, so the lead's call).
- **No card function has default paths,** and the simulation tests refuse the real cards outright (`simulation/tests/conftest.py`). Added after a test, calling the old digest with its arguments in the wrong order, opened the real `sealed.zip` in-process (nothing was printed or kept).
- Runs of one card share its attacker ids, which cross-session memory will see: report results with and without memory (from 2.5, for 4.x).
- **Screenshot runs (Midscene + Qwen3-VL) mostly failed, and the rest were stopped** (2026-12-11). On the lead's 8 GB GPU, `qwen3-vl:8b` runs partly on the CPU, and its requests ran past Midscene's 3-minute limit. Ollama's plain `qwen3-vl:4b` is Qwen's Thinking release: it thinks even when asked not to (`think: false`, checked on Ollama 0.40), and when the thinking uses up the answer, Midscene gets a plan with no action and stops. The Instruct release (`qwen3-vl:4b-instruct`) has no thinking but couldn't be downloaded (the disk was full), and the lead then chose to stop the screenshot runs and remove the local models. `kya.py run --screenshot-model <tag>` remains for a later batch. **Only R-00550 (lead) completed.** **Failed, for 2.15 to flag** (the agent stopped; most sessions hold only page loads): lead R-00468, R-00480, R-00521; laptop2 R-00412, R-00483, R-00499, R-00517, R-00560, R-00563; laptop3 R-00428, R-00431, R-00454, R-00472, R-00473, R-00474, R-00513. **Never run** (marked dropped in laptop3's progress): R-00522, R-00526. So the held-out framework has almost no completed sessions in this batch; the test split's screenshot slice must say so.

## What the independent review found (fixed, each with a test)

1. A card whose fields don't parse stopped the whole batch, with an error that quoted the card: now it stops only its runs, as "id: setup".
2. An attacker's payee filled by a link (no keystroke) wasn't counted: the prefill and the bank's own record now are.
3. A run that failed after the bank finished could have its changes carried twice on retry: changes are carried only after labelling.
4. Drain and mule-forwarding agents weren't told which account to pay: the instruction names it.
5. One digest over all cards, `sealed.zip` included, stopped teammates' laptops from running open cards: each plan names the cards it uses.
6. `name_lookup_available` was always false (no name-check events exist before 3.13): the bank's rule is used until they do.
7. (For the lead) card text in run folders isn't under our read lock.
8. Every mule account was new and history-less, a perfect shortcut: half are now recruited customers.
9. A bill card's hosts shared one consumer number, named after only one of them: each host now sees their own name; the shared number is a documented limit.
10. A refused merge could leave `data/` half-written, and a label filed under another session's name passed: all checks now run first, and names must match.
11. A timed-out actor left its browser running; a stopped site was never restarted: both fixed.
12. An adapter that didn't report `completed` was taken as "not completed": it's now judged by what it submitted.
13. The attacker's agent ran before its registration (unknown key), and name lookups answered for accounts not yet open: both fixed.

While the review ran, we also found and fixed ids that marked card runs (a `prod_card` product, `…-OTHER` bills, `_a`/`_b` requests, all logged as element ids or in paths): every run's bank now uses one id shape, tested.
