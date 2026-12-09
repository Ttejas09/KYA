# console/: analyst console for the live demo

**Owner:** TEAM.
**Brief refs:** the finals demo must run a human, a legitimate-agent and a malicious-agent session in real time, showing the agent class, trust score, action and reason codes (brief p.12). **Design refs:** show pieces (p.28).

## What it shows

- A live list of sessions.
- A trust line over the session's events, made by re-scoring the log prefix after each event. It shows the hijack moment visually.
- A decision card with:
  - the class, score and action;
  - the ranked reasons, the decision line and the counterfactual;
  - the expected cost of each action;
  - the lane scores;
  - the evidence, with links to the cited events.
- A replay mode for recorded sessions, as an offline backup in case the venue Wi-Fi or the LLM API fails.

## Rules

- Read-only. Use only the `POST /score` API and the audit log; never import `engine/` internals.
- Synthetic data only.
