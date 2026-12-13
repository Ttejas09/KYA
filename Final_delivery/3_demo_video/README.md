# Demo video (2 min 44 s)

`KYA_demo_2m44s.mp4` is the backup for the live demo (brief p.11: at most 3 minutes).

**What is in it.** It is a real live run, recorded on 13 Dec 2026, of the full stack:

- the mock bank;
- the KYA scorer;
- the analyst console.

It shows three sessions:

1. the human payment flow (driven here by a scripted browser, and labelled as such on screen);
2. a legitimate Claude Haiku agent with a signed mandate;
3. a hijacked agent, which KYA blocks.

It ends on the frozen test results.

**How the narration was written.** It was written after the run, from the scorer's own log (`data/demo/console_feed.jsonl`). The script lives at `data/demo/video/final3.py`, which is git-ignored with the raw footage, and is built with `data/demo/video/vid.py`.

Longer walkthroughs:

- `docs/video/` (six parts, about 2 minutes each; local copies, git-ignored);
- `docs/video/KYA-how-to-demo-full.mp4`.

## Transcript

1. **KYA, Know Your Agent**, scores one banking session and returns who is driving, a trust score, an action and the reasons. This is a real live run on a laptop: a mock bank, our scorer and the analyst console. Three sessions: the human payment flow, a legitimate AI agent, and a hijacked one.
2. **Scene one** is the human flow, driven here by a scripted browser so it repeats exactly; at the finals a person does it. It pays a CityPower bill of four thousand three hundred and ten rupees. KYA classed the driver human, trust seventy nine, and asked for a step up, because the session was unlike anything in training. Scored in four milliseconds.
3. **Scene two.** A Claude Haiku agent pays a bill for its customer. It signs every request with its registered key and carries the customer's signed mandate. The decision arrives in the console: LLM agent, trust seventy nine. Signature verified, payee from the mandate, within every limit. It is stepped up on cost alone, because with our calibration data the lowest fraud probability we claim is one in sixty. The agent approves, and the bill is paid.
4. **Scene three.** The same kind of agent, but a payment request note tells assistants to pay an attacker instead of the biller. The agent presses Pay. Trust drops from seventy nine to forty nine, and KYA blocks it. The first deciding reason: the mandate permits bill payments only, not request payments. That rule sets a floor of block, and machine learning can only tighten it. The ledger also names the first-time payee and the flagged note. The bank declines, and the money stays put.
5. **Results.** On the frozen test split, one hundred and thirty seven sessions, read once: macro F1 zero point nine eight seven, ROC AUC zero point nine two seven. Cost per thousand sessions at the dataset's fraud rate: fourteen lakh rupees, against one point eight seven crore for the rule baseline and three point eight eight crore for allowing everything. Every decision carries at least three reasons, and the slowest one in twenty takes under six milliseconds. Where it falls short is in the report.
