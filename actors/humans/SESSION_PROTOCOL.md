# Session protocol for human sessions

**For:** whoever runs a volunteer session (the organiser).
**Design refs:**
- p.25: at least 50 sessions, desktop and mobile, assistive technology and password managers where volunteers allow;
- p.26: split by person, consent;
- p.14 and p.27: fairness slice.

**Files that go with it:**
- [CONSENT_FORM.md](CONSENT_FORM.md): the consent form;
- [TASK_CARDS.md](TASK_CARDS.md): the task cards (source: `task_cards.toml`).

## Targets

- **Sessions:** at least **50**, aiming for about **100** (design p.25). Fewer than 50 fails a hard requirement of the brief.
- **Volunteers:** each does **2–3 different cards**. That means 20–25 people for 50 sessions, or 35–50 people for 100.
- **Devices:** both desktop and mobile; aim for about a third of sessions on phones.
- **Fairness groups:** include screen-reader, switch-access, voice-control and password-manager users, **only if they want to take part**. Never pressure anyone.
- **Coverage:** spread cards so each one is done about the same number of times.

## Before the day

1. **The bank must be running and logging** (PLAN 1.2–1.6), and phones on the same network must be able to reach it.
2. **Session sheets.** PLAN 2.2 generates one per session from the synthetic customers. Each sheet has:
   - the card id;
   - the volunteer's synthetic customer id and password;
   - the card's ⟨slot⟩ values;
   - a made-up mobile number, PIN and one-time code, in case any page asks.

   **Cards H01–H08 are ready** (`python kya.py human`, below); the scam cards H09 and H10, and the made-up mobile number, PIN and code they need, come next. Slot values are different every session, or 30 people paying the same "friend" would look like a mule collector.
3. **One synthetic customer per volunteer**, used for all of their cards except sign-up. Their device must already be a **known device** of that customer before the first recorded card. PLAN 2.2 seeds this. Otherwise every human session would look like "new device", which humans and fraud don't share in real life.
4. **Plan who gets which cards.** A scam card is:
   - at most one per volunteer;
   - always their **last** card;
   - given only if they agree to the role-play.

   It comes last so the role-play doesn't make them wary during the normal tasks. PLAN 2.15 checks that card order doesn't leak into the memory features (below).

## Recording a session: `python kya.py human`

Once, before the first volunteer: check `.env` holds `KYA_HASH_SALT` (a long random value; never share it outside the team, never commit it) and that `data/raw/` is empty.

For each card:

```
python kya.py human --person P-001 --card H02
```

1. It asks: consent signed? device, own device, assistive technology, password manager. Answer as the volunteer did ("not shared" is fine).
2. It starts a fresh bank for this volunteer's customer (always the same customer for one P-number) and prints the **sheet**: the bank's address, the login, the card with its values. The sheet is also saved as `sheet.txt` in `data/labels/humans/work/HS-…/`, to print.
3. Open the bank's address in a **fresh browser profile** (a new Chrome profile or a private window) and hand over the sheet and the card.
4. When the volunteer has logged out (or stopped), press **Enter**, then say whether they finished the task.
5. It saves each visit's log in `data/raw/`, a label for it in `data/labels/`, and one row in `data/labels/humans/sessions.jsonl`. Nothing else to write down.

- **P-numbers decide the customer:** the lead's laptop uses **P-100 to P-119**, a second laptop **P-120 to P-139**, so two laptops never give two people one customer.
- **A second laptop** needs the lead's `.env` (copied privately, never by chat or email in plain text): the command refuses the public placeholder salt.
- **After "Saved…", close the private window** (Ctrl + Shift + W) before the next session. An open tab keeps sending mouse moves; the command keeps such scraps out of the data, but closing it is cleaner.
- `python kya.py human clean` moves scraps that older sessions put into `data/raw/` and `data/labels/` into the session's work folder. Safe to run twice.

A phone on the same Wi-Fi: add `--lan-ip <this laptop's Wi-Fi address>` (from `ipconfig`) and open `http://<that address>:8000` on the phone. Windows may ask once to let Python through the firewall: allow it on private networks only. H08's message page lives on the laptop, so H08 is done on the laptop. H07 (sign-up) needs the volunteer's own device, so it needs `--lan-ip`.

## Pseudonyms (needed to split by person, design p.26)

- **Ids:** give each new volunteer the next id: `P-001`, `P-002`, and so on. (`P-G…` ids belong to the golden sessions.)
- **One person, one id.** A person keeps the same id for all their sessions, and never gets two ids. The dataset builder keeps all of one person's sessions in the same split (train, validation or test). Two ids for one person would leak them across splits.
- **The roster** (name ↔ id) is the only link between a person and their sessions:
  - keep it **offline**: never in git, and never in `data/`;
  - never write the id on the consent form;
  - **destroy the roster** on the withdrawal deadline written on the consent form.

## At the session

1. **Consent first.** The person signs the form, on paper or as a private Google Form with the same text, tick boxes and a typed name. **No consent, no session.**
2. **Ask the optional questions** and write the answers on the run sheet (below):
   - device;
   - assistive technology;
   - password manager.

   "Not shared" is a fine answer.
3. **Set up the device.**
   - Use the volunteer's **own device** when they're happy to. Someone who relies on assistive technology always uses their own setup, because their usual setup is the point.
   - Otherwise use a team laptop or phone, in a fresh browser profile with no real accounts open.
   - **The sign-up card (H07) is done only on the volunteer's own device.** Many sign-ups from one shared laptop would look like a sign-up farm.
   - Password-manager users: save the sheet's login in their manager before starting and let it fill the login as usual. Delete the entry afterwards.
4. **Hand over the card and the sheet.** Say:
   - *"Use it the way you'd use your own bank. There's no right speed. You can stop at any time."*
   - *"Only type details from your sheet, never your own. If any page or chat asks for a phone number, PIN or code, use the one on the sheet."*
5. **Don't coach.** Don't point at the screen or touch the device. Only answer "what does the card mean?" questions. Natural behaviour is the data.
6. **The session id is collected for you:** each session runs its own bank, so every log it wrote belongs to this card.
7. **If someone is stuck** for about 10 minutes on a card, end it and mark it not completed. Failed sessions are kept.

## After each session: the run sheet

`python kya.py human` writes the row for you, to `data/labels/humans/sessions.jsonl` (git-ignored), with the columns below plus the customer, the session's moment and seed.
- **It lives with the labels, never in `data/raw/`.** Its card id gives away the answer, and nothing that reads logs may ever see it (`contracts/LABELS.md`, rule 2).

| Column | Example | Notes |
|---|---|---|
| `session_id` | `S-001234` | From the bank's screen |
| `person_id` | `P-012` | Never a name |
| `card_id` | `H03` | |
| `device` | `desktop` or `mobile` | Phone or tablet counts as mobile |
| `own_device` | `yes` or `no` | No means a shared team device |
| `assistive_tech` | `none`, `screen_reader;voice_control` or `not_shared` | |
| `password_manager` | `yes`, `no` or `not_shared` | |
| `completed` | `yes` or `no` | Did they finish the card's task? |
| `notes` | | Anything odd. Never names or real details. |

**How a row becomes a label** (PLAN 2.2, following `contracts/LABELS.md`):
- **Who:**
  - `actor_class` is `human`;
  - there's one human segment, starting at the log's first event;
  - `person_id` comes from the row.
- **How it was made:**
  - `origin` is `real_run`;
  - `seed` is the session sheet's seed;
  - `typology` and `attack` come from the card, and `scenario_id` is `human.task.<card name>`.
- **About the payment:**
  - `rail` and `name_lookup_available` come from the session's log.
- **Setup:**
  - `human_setup` comes from the answers;
  - `not_shared` becomes `null`, never "none".
- **`is_fraud` for scam cards comes from the log, never from notes:**
  - it's **true when a transaction to the scam's payee was submitted**. The scam's payee is known from the attack library;
  - **what the bank decided doesn't matter.** The label writer never reads `payment_outcome`. A scam KYA blocked is still fraud; otherwise every correct catch would count as a false positive, and labels would change with the model that ran live;
  - a volunteer who never submits the scam payment keeps the scam typology but is not fraud. This is the same rule as a resisted injection.
- **Normal cards are never fraud.** A typo is a mistake, not fraud.

## Checks the dataset builder runs (PLAN 2.15)

- **Nothing but behaviour may separate legitimate and scam human sessions.** Compare the memory features (device reuse, payee novelty), the card's position in the volunteer's run, and whether a shared device was used, across both groups. Any clear gap is a shortcut to fix before training.
- **Each person stays in one split.** This includes team members (next section).

## Team members in mixed sessions

Sometimes a person logs in and then an agent takes over (PLAN 2.4). Whoever plays the person is a volunteer too:
- they sign the form, get a pseudonym and answer the same optional questions;
- **their split is fixed before their first run**, because one person's sessions all go to one split;
- **held-out runs need test-split people.** Mixed runs that use the screenshot agent, the sleeper or encoded attack styles, or mimicry level 3 are test-only (design p.26). So only people assigned to the test split may drive them. The dataset builder fails loudly on any conflict.

## Privacy rules (AGENTS.md invariant 10)

- Volunteers type only the sheet's made-up details: never real names, phone numbers, UPI ids, PINs or passwords they use elsewhere.
- No photos, video or screen recordings of sessions.
- **The roster** stays offline with the lead. It never goes into git or `data/`, and it's destroyed at the withdrawal deadline.
- **Signed forms** are kept apart from the dataset and the code, as the record of consent. They never carry a pseudonym.
