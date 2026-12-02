# Status

Phases 1–5 are complete. FastAPI seeds the 25 waiting claims in SQLite and serves the queue, full claim evidence and published policy wording. The dashboard shows the claims queue, case evidence, agent activity and read-only instructions.

Run `uv sync` and `npm install` from the repo root, then run `npm run dev`. SQLite defaults to `undercover.sqlite3`. Set `UNDERCOVER_DB` to use a different file.

The API records claim decisions, handler sign-offs and simulated payments. A payout over $1,000 cannot be paid before an eligible handler signs off.

Set `OPENROUTER_API_KEY` in the root `.env`. The default model is `openai/gpt-6-luna` with low reasoning effort. Set `MODEL_NAME` to override it.

- `uv run -m agent CLM-1001` works one claim.
- `uv run -m agent` works every waiting claim in queue order.

Handlers can select their name on a claim waiting for sign-off. The dashboard requests payment after sign-off and offers a retry for an eligible unpaid approval.
