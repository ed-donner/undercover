# Status

The pilot is being built from `docs/PLAN.md`. Done so far:

- Phase 1: the database and the read API. `backend/` holds the claims queue in SQLite, seeded from `data/` (never `data/evals/` or `data/security/`), and serves the claims, policies, customers, handlers, policy wording and the agent's instructions.
- Phase 2: decisions, payments and the sign-off rule. The backend records steps and decisions, pays approved claims, and refuses any payment over $1,000 until a handler signs off; the sign-off releases the payment. Claims move through `waiting`, `in_progress`, `waiting_for_sign_off` and `decided`.
- Phase 3: the UnderCover Agent. `agent/` works one claim through the API with six tools bound to that claim, using the instructions in `backend/instructions.md`, which the backend serves. The harness streams the run and records each tool call, tool result and message as a step.
- Phase 4: the dashboard. `dashboard/` has three screens in the brand's fonts and colors, in light and dark mode: the queue with a count of claims in each state, each claim in full with its decision, policy and customer, and the agent's instructions, read only. The queue and the claim refresh every two seconds.

Still the skeleton: the end-to-end tests.

## Commands

- `uv sync` and `npm install`: install everything
- `npm run dev`: start the backend and the dashboard
- `uv run -m backend.seed`: rebuild the database (`undercover.db`, or the file in `UNDERCOVER_DB`) from `data/`
- `uv run -m agent`: work every waiting claim in queue order (needs the backend running)
- `uv run -m agent CLM-1001`: work one claim, or resume one whose last run stopped early
- `npm run check`: every check
