# The actor lane's base features

- **Date:** 2026-12-11.
- **Decided by:** the builder, within PLAN 2.7 and design p.12–13, which the lead asked to build ("ok build all of them one by one"). The thresholds below are our choices; the lead can change any of them before model A is trained (PLAN 2.8). After training, a change means retraining.
- **Code:** `engine/actor_features.py` (`base_features`, `feature_vector`, `BASE_FEATURES`); tests `engine/tests/test_actor_features.py`. Commit `85f9a34`.

## What goes in

Only the brief's six event types and their base fields: `event_type`, `timestamp_ms`, `page`, `element_id`, `device`, `client`, plus a payment's `amount`. The log is cut down to that first, so:
- the features are the same on a base-only log and an extended one (tested on every golden);
- no identity field can reach a feature (invariant 7): not the agent id, mandate or signature check, the device or network hash, the customer, session or payee id. A test changes all of them and expects identical features, and another checks the file never names one.

## The 31 features

| Group (design p.12–13) | Features | Our thresholds and why |
|---|---|---|
| Timing | events; duration; median gap; gap spread (CV); gap entropy over roughly doubling bins (50 ms … 15 s); share of gaps under 150 ms; share over 1.5 s; share of clicks after a pause of 800 ms or more | 150 ms: quicker than a person reacts to something new on screen. 1.5 s: long enough to read and decide. 800 ms: looking for the button before clicking |
| Forms | keystrokes; keystrokes per field; median time per keystroke within a field; keystroke-gap spread; median time to fill a field; share of forms sent with no typing on their page | A field is (page, element id); its time per keystroke needs at least two keystrokes |
| Navigation | page views; distinct-page share; share of pages reached with no click or form sent in the 5 s before; same page twice in a row; API calls per minute (over at least 1 s); API-gap spread; share of forms sent again within 10 s | 5 s: a page that follows a click arrives well within it. 10 s: a form sent again that soon is a retry |
| Environment | automation flag; headless user agent; a default automation window (800×600, 1280×720, 1024×768); a window exactly the size of the screen; timezone outside India; language without an India region; touch input | Defaults of Selenium/Puppeteer, Playwright and a common headless size |
| Stake-blindness | time on the payment page before paying; log10 of the amount; that time against the median time on other pages | "Humans slow down on a high-value confirmation screen" |

**A feature the log can't support is missing (None, NaN in the vector), never 0** (invariant 3). A visit with no typing has no typing speed. A plain-HTTP visit has no window size.

## What the recorded visits are for

The 85 recorded volunteer visits are used only to check that every feature comes out finite and fast (about 0.6 ms a visit, the longest 409 events). **They were not used to choose or tune any feature:** some of those volunteers will be in the test split (PLAN 2.15), and choosing features from their numbers would leak.

## Not here

The extended features (mouse rate and teleport clicks, pointer curvature and jerk, Fitts's law, click offset from the element centre, values with no keystrokes, elements never scrolled into view, click grids) are PLAN 3.1. Probes are PLAN 4.2. The models are PLAN 2.8 (model A on these features) and 3.2 (model B).
