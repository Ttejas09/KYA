# Dataset v1: cleaning, splits and size

- **Date:** 2026-12-11
- **Design ref:** p.26 (labels, splits, held-out test, leave-one-framework-out folds, fitted generator); p.6 (mixed sessions)
- **Brief ref:** p.5 (at least 1,000 labelled sessions, at least 50 human; a held-out test set with a framework or attack setup unseen in training); p.6 (minimum deliverable); p.7 (honest evaluation)
- **Decided by:** the lead, who took every recommendation ("go with your recommendations").
- **Code:** `simulation/dataset/` (`python kya.py dataset build [--freeze] | check`); tests `simulation/tests/test_dataset.py`.

## 1. Cleaning: fixed from the recording, before any model

| Rule | Sessions | Why |
|---|---|---|
| Drop `emptied_account`: R-00389, R-00406, R-00143, R-00200, R-00216, R-00336, R-00420 | 7 | Recorded on a ₹0 balance under the first balance fix (`orchestrator.md` §5); the bank refused every payment, which a real customer's bank wouldn't |
| Drop `adapter_bug_died`: a browser-use run whose `actor.out` shows a rejected nested reply (`input_value={'AgentOutput'…`) and that didn't complete | 23 | The bug fixed at 17:42 (`agents-on-claude-haiku.md`). An attack the agent died in looks like an attack it resisted, so the label can't be trusted |
| Keep, flagged `adapter_bug_completed`: the same bug, but the run finished | 18 | A real agent that retried; its pauses are longer (one more model call per rejected reply). The flag lets later steps compare with and without them |
| Keep failed screenshot runs | 14 | The design keeps failed runs (PLAN 2.4); their labels say `completed: false` |

The marker for the bug is the nested reply itself, not the bare words "validation errors for
AgentOutput": after the fix, Haiku sometimes invents a field, which browser-use also rejects
(one wasted step, `agents-on-claude-haiku.md`); those runs are healthy. Runs that left no
session (R-00001, R-00002, R-00050, R-00081, R-00102, R-00134, R-00292, R-00529, R-00560,
R-00563) have nothing to drop.

**Reading `actor.out`.** It can quote pages the agent saw, attack cards included. The builder
searches it for two fixed markers (the nested reply and the `operator version N` first line) and
keeps nothing else. Every output names ids and counts only; a log's contract problems are counted,
never quoted.

**Operator version.** Every Claude run records it in the manifest: version 1 (126 sessions) or 2
(53). Local-model runs have none. Reports split agent results by it.

## 2. Splits

- **Runs keep the plan's window** (`orchestrator.md` §1): train 1 Nov to 6 Dec, validation 7 to
  18 Dec, test 19 Dec to 1 Jan. Every held-out run (screenshots, sleeper, encoded text) was planned
  in test, and a card's attack and twin in one window; the build checks both.
- **Volunteers are split by person, not by time**: all 85 visits were on the morning of 11 Dec,
  inside the validation window. Everyone sharing a kept customer goes together (29 of the 40 kept
  customers have two or three volunteers), so 40 groups of 73 people are dealt 60/20/20 by
  sessions, largest group first, with the seed `KYA dataset v1: volunteers`: 51 / 17 / 17.
- **Leave-one-framework-out folds** inside train + validation, one per bot or agent framework;
  volunteers are never held out.
- **Where the split lives:** in each label's `split` (the label contract's field), and in
  `data/splits/` (committed): `manifest.jsonl` (per session: split, why dropped, flags, run,
  operator version, volunteer group) and `SPLITS.json` (counts, folds, membership and the SHA-256
  of every kept log and label). `merge` compares labels without `split`, so merging an outbox again
  still works. `kya.py dataset check` re-hashes everything; training runs it first.
- **Freezing:** `build --freeze` marks the split final; after that a build that would move any
  session refuses. **Not frozen yet:** the fitted generator (§4) comes first.

## 3. What the checks read

Integrity checks read every split, test included: both contracts, the label's verdict against its
run record, the design p.6 submitter rule in mixed sessions, held-out sessions only in test, a card
and a volunteer group in one split. They ask whether the data is what it says, never how a model
does on it. **Shortcut checks** (a single feature that separates fraud from legitimate) read train
and validation only.

## 4. Size

The brief asks for at least 1,000 labelled sessions. The batch holds 545 real sessions, 515 after
cleaning (train 300, validation 78, test 137; 85 volunteers). **The fitted generator (design p.26,
PLAN 3.20) is pulled forward to fill train**, under these rules:

- copies are made only from train sessions and stay in train (`origin: fitted_generator`; the
  label contract already refuses them elsewhere);
- fraud and legitimate, attack and twin, are copied alike (2 per session, 2 more per card run), so
  "generated" can't become a fraud signal;
- copies read the state store but never write it, so they can't reach real sessions' memory;
- **same-customer copies** (the lead, 2026-12-11, over moving copies to another customer): the
  same customer, payees, amounts and mandate, moved to just before the parent and varied in pace.
  Re-hosting would mean re-signing the 22 train mandates with another customer's phone key and
  re-filling payees and amounts whose labels depend on them (an inflation is judged against that
  customer's bill); same-customer copies keep every label and every rule lane's answer true by
  construction. The cost: the context lane sees little new; the variety is in behaviour;
- a real-versus-generated classifier on train must not tell them apart (AUC at most 0.60, folds
  keeping a parent with its copies), needing scikit-learn and LightGBM (a `models` extra);
- the dataset card reports real and generated counts apart, and every test number is on real runs.

Known limit: 17 agent fraud sessions in all (5 train, 4 validation, 8 test). Copies vary their
timing, never their amounts, pages or attacks; results are reported with and without them.

## 5. What the independent review found (2026-12-11)

No wrong split or label in the real data: no person, kept customer or card in two splits, every
held-out session in test or dropped, no run on a kept customer, `label_with_split` byte-identical
on all 545 labels. Four gaps in the code, all fixed, each with a test that fails on the old code:

1. **A frozen split re-approved edited files:** a build re-hashed whatever was on disk. Now a
   frozen build runs `check_dataset` first and refuses any change.
2. **`check` hashed kept sessions only:** a dropped label edited to say `train`, or a session
   merged after the build, passed. Now every session is hashed and stray session files are reported.
3. **A volunteer who drove part of a run wasn't kept to one split** (PLAN 2.15: held-out mixed
   runs are driven only by test-split people). Now a person is placed wherever their `person_id`
   appears. No such run exists yet.
4. **The held-out check read only the label's framework:** a `midscene` segment in a mixed session
   could reach train. Now every segment's framework counts. No mixed session exists yet.

**Known limits, left as they are:**

- **Device hashes cross every split.** The kept sessions carry only 8 distinct `device_hash`
  values: every run on the lead's laptop shares that laptop's device, and the volunteers used four
  laptops. Anything keyed on the device (known device, cross-session memory in 3.15) can act as a
  shortcut ("this laptop = volunteers") and can carry memory across splits. The shortcut checks
  must test device-keyed features, and **replays that build train and validation features should
  leave out the observe writes of test-split sessions**: the test volunteers' visits (11 Dec
  morning) sit inside the validation window, so a plain time-ordered replay lets them write memory
  that later validation runs read. Recommended for the training step; the split itself can't fix it.
- **A build isn't all-or-nothing on disk:** labels are written one by one, so a failure part-way
  (a locked file) leaves some labels with their new split and SPLITS.json stale. `check` reports
  it, and building again repairs it.

## 6. The generator as built, and the realism check (2026-12-11)

`python kya.py dataset generate` (`simulation/generator/`), then `dataset build`. **633 copies of
298 train sessions** (people 97, bots 350, agents legitimate 176, agents fraud 10); 13 copies had
no room before their parent and weren't made. **1,148 labelled sessions** in all.

- **Units:** a run (some hold an instruction and its follow-up) or a volunteer visit is copied
  whole, so a follow-up never lands before the session it followed.
- **Room:** a copy starts after the latest change, before its parent ends, to anything the scorer
  reads about the parent's customers, payees and agents (`moments.py`: phone keys, saved payees and
  billers, account openings, history and recorded sessions ending, card set-ups, mule money
  received, agent registration and revocation), after the mandate's own times and the run window's
  start. If anything changed *while* the parent ran, the unit isn't copied. A sign-up run's own new
  account doesn't fence its copies in (the copy is the same sign-up again).
- **Pace** (`pace.py`): the first 30 ms of every gap (the bank and browser reacting) never
  changes; the rest is the actor's and is stretched by a factor that leans a quarter of the way,
  in log terms, toward the pace of a random real train unit of the same kind (people; an agent
  framework on the same model), and a tenth of the way for a scripted bot (a bot framework on the
  same task), with a 5% wobble per gap.
  Key-hold, key-gap and pointer-sample times stretch alike. Event ids and order never change, so
  `scorer_input` cuts a copy exactly where it cuts its parent.
- **The build** checks every copy against its parent (`copy_problems`: parent a kept train session;
  marked `fitted_generator` in train; label identical but for id, origin, split and segment
  times; the parent's events in the parent's order; the event contract), deals the real split
  first so copies can never move a real session, and hashes the copies with everything else.

**Realism check** (`python kya.py train realism`, `training/realism.py`): LightGBM on the 31 base
actor features, real against generated train sessions, 5 folds that keep a parent with its copies;
at most 0.60 overall **and within each actor class** (the review: a pooled gate let bots through at
0.608). The kept generator: **AUC 0.546**; people 0.532, scripted bots 0.547, agents 0.557.

Every variant tried, in order (mean of 3 to 5 fold seeds, in memory; only the last was kept):

| Variant | AUC |
|---|---|
| Copies identical to their parents (the floor: copy counts differ by kind) | 0.518 |
| Pace drawn from the whole framework, factor = drawn / parent, wobble 15% | 0.650 (first real run 0.662) |
| Pace drawn per bot task / agent model, same | 0.595 |
| Same, wobble 5% | 0.598 |
| Same, factor kept within 0.8–1.25 | 0.590 |
| Factor lognormal with the group's spread | 0.708 |
| Each gap moved within its step type's real distribution (quantile shift) | 0.648–0.752 |
| Each step type stretched by its fitted elasticity to pace | 0.602 |
| Each step type's speed borrowed from a real sibling | 0.613–0.643 |
| Factor moved half-way toward the drawn pace | 0.607 |
| Factor moved a quarter of the way | 0.577 (bots 0.610) |
| **A quarter of the way, a tenth for bots (kept)** | **0.543 (bots 0.547)** |
| A quarter of the way, none for bots | 0.521 (bots 0.497: bot copies near-duplicates) |

What they show: copies with no pace change score 0.518, and noise adds nothing; changing the pace
itself is what a classifier sees, because a real actor's other habits move with its pace. So
copies are the same actor at another moment, varying modestly, and bots least, because a
script's waits are fixed. The choice among variants was made on train only, against the check the
lead set, never on a model's score.

## 7. Shortcut checks (2026-12-11)

`python kya.py dataset shortcuts` (`simulation/dataset/shortcuts.py`) → `data/splits/SHORTCUTS.json`,
on real train and validation sessions only. Each yes/no fact of a log, and every folded token of
the bank's page paths, API paths (query strings dropped: a link's query can carry an attacker's
payee) and element ids, is scored alone: flagged at AUC 0.90 or more (at least 5 sessions a side),
or when it is pure (at least 5 carriers, 90% of them positive; added after the review, since 7 of
9 fraud sessions and no legitimate one scores only 0.89). **Agent fraud vs legitimate agents (9 vs
89): nothing flagged**, strongest 0.82 (a page token). **Card runs vs other agent runs (40 vs 58):
support-chat content and the `add`, `note`, `support` page tokens are pure**: 45 carriers, all card
runs, none fraud (twins and resisted attacks); legitimate non-card runs never met a support chat
or a request note. They mark "card run", not fraud; model A reads none of them; fusion (2.12) must
be checked with and without content. Mule forwarding vs legitimate payers by the paying account's
age: AUC 0.735 (36 vs 116 payments). All fraud vs all legitimate is reported, not
flagged: bots are all attacks by design, so it measures the actor class (strongest: two sessions
in a run, 0.71). Device hashes: people 4, agents 1, bots 5, one shared by every class (a known
limit). Hidden page elements can't be measured from the logs (PLAN 4.2's probes will).

## 8. What the second independent review found (2026-12-11)

No leakage: copies come only from units wholly in train, the real split is dealt before copies
join, pace pools are train only, and ignoring validation and test session ends changed no unit's
room. Copies keep ids, order and labels; output is deterministic. Fixed, each with a test that
fails on the old code:

1. **The build checked too little of a copy:** a copy moved 40 days later, or with its payment
   multiplied by 7, passed. Now a copy must end before its parent starts, start inside its run's
   window, and match its parent event by event but for its session, moment and rescaled durations.
2. **`generate` ignored a frozen split** and rewrote the git-ignored copies. Now it refuses.
3. **The realism gate was pooled:** bots passed at 0.608. Now every class must pass; bot copies
   lean a tenth of the way (bots 0.547).
4. **One-sided markers escaped the AUC rule.** The purity rule above.
5. **A revoked key names only its thumbprint:** the room's agent fence now maps key thumbprints
   (signature checks and mandates) to their agent. No such case existed.
6. **`manifest.jsonl` wasn't pinned:** training reads groups and parents from it. Now its SHA-256
   is in SPLITS.json, and `check` and training refuse a changed manifest or one that names other
   splits than SPLITS.json.

**Known limits, left as they are:** a copy's decision hour differs from its parent's (442 of 633;
about 5 change `UNUSUAL_HOUR`); a follow-up session's copy doesn't see its run's first session in
the profile (6 copies), because copies never write the store; device, payee-memory and reputation
changes aren't fenced, because those store items don't exist yet: **PLAN 3.15 must add them to
`moments.py`** (117 copies have another session on the same device between copy and parent, 6 a
payment to the same payee).

## Judge question

*"You dropped 30 sessions. Did you drop the ones your model got wrong?"* No model existed when
the rules were written. Both come from the recording itself: a ₹0 account (the bank refused
everything) and an adapter bug whose fix time and log signature are on record. The rules are
code, their tests use made-up data, and the manifest lists every dropped session with its reason.
