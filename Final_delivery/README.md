# KYA (Know Your Agent): final delivery

Perfios × Techfest IIT Bombay 2026, Problem 2: real-time detection and trust scoring for AI agents in banking sessions.

This folder holds every item the brief (p.5, p.7, p.11–12) asks to be produced, mapped below.

| Brief asks for | Where | Notes |
|---|---|---|
| Code repository with a README: setup, how to run the demo, how to reproduce every number (p.11) | the repo root, [`../README.md`](../README.md) | `python kya.py setup`; demo: `python kya.py demo up` ([`docs/DEMO.md`](../docs/DEMO.md)); numbers: `python kya.py eval reproduce` |
| Technical report, at most 6 pages: framing and assumptions, data, approach, results against every metric, limitations and ethics (p.11) | [`1_technical_report/KYA_technical_report.pdf`](1_technical_report/KYA_technical_report.pdf) (6 pages), with its Markdown source | §1–8 are the frozen report ([`docs/report/`](../docs/report/)); §9, one page, adds the fusion retrained on hijacked agents (not deployed) |
| Results summary table: one row per success metric, with value, test set and baseline; "not attempted" rather than omitted (p.11) | [`2_results_summary/RESULTS_SUMMARY.md`](2_results_summary/RESULTS_SUMMARY.md) | headline = frozen v1 test (137 sessions); supplement = v2 blind test (148 sessions) |
| Demo video, at most 3 minutes, as a backup for the live demo (p.11) | [`3_demo_video/KYA_demo_2m44s.mp4`](3_demo_video/KYA_demo_2m44s.mp4) | a real live run; transcript in [`3_demo_video/README.md`](3_demo_video/README.md) |
| Live demo: at least one human, one legitimate-agent and one malicious-agent session, showing agent class, trust score, action and reason codes (p.12) | `python kya.py demo up`, then `python kya.py demo agent legit` and `... hijack` | step-by-step: [`docs/HOW_TO_DEMO.md`](../docs/HOW_TO_DEMO.md); offline backup: `python kya.py demo replays` |
| Scenario note: typologies covered and the cost matrix used (p.12) | [`4_scenario_note/SCENARIO_NOTE.md`](4_scenario_note/SCENARIO_NOTE.md) | the brief's default matrix, unchanged |
| Generator, dataset and labels, for reproducibility (p.5) | [`5_dataset/README.md`](5_dataset/README.md) | two archives, made by the lead: `kya-dataset-v1.zip` (the frozen headline) and `kya-dataset-v2.zip` (v1 plus batch B2, for the retrained-fusion supplement) |
| Finals talk: 20 minutes of presentation and live demo, then 5 minutes of Q&A (problem and approach, live demo, results summary table, limitations and next steps) | [`6_presentation/KYA_finals_talk.pptx`](6_presentation/KYA_finals_talk.pptx) (20 slides + 4 backup, speaker notes with timings) | rebuilt from [`docs/talk/pptx/build_deck.js`](../docs/talk/pptx/build_deck.js) (pptxgenjs); slide 4 is the architecture diagram |
| Declare paid APIs, state assumptions, honest held-out results, a baseline (p.7) | report §4 and §7; root README "Data and paid APIs"; [`docs/decisions/assumptions.md`](../docs/decisions/assumptions.md) | agents ran on Claude Haiku 5.5 (paid API credits); the test split was opened once; the rule baseline was frozen before any data |

**Before submitting** (lead):
1. `python kya.py dataset pack --out Final_delivery/5_dataset/kya-dataset-v1.zip`
   and `python kya.py dataset pack --v2 --out Final_delivery/5_dataset/kya-dataset-v2.zip`
2. Check the report PDF prints at 6 pages.
3. Push.
