# Mock bank framework and telemetry injection

- Date: 2026-12-09
- Design ref: p.24, p.32 (builder choice, PLAN 1.2)
- Question: Which web framework should the mock bank use, and how should `telemetry.js` be injected?
- Options considered:
  1. FastAPI + Jinja2 server-rendered HTML + plain JavaScript (`base.html` template block).
  2. React/Vite SPA talking to a JSON API.
- Decision: FastAPI + Jinja2 + plain JavaScript, with `/telemetry/telemetry.js` loaded in `bank/app/templates/base.html` (`{% block telemetry_scripts %}`).
- Why: Zero front-end build step on Windows/Mac, fast server-rendered forms with fixed `id`s for `element_id` logging, works for plain-HTTP bots without JS, and keeps `telemetry.js` injection in one template block.
