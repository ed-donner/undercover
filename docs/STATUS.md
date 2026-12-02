# Status

Phases 1 and 2 are complete. FastAPI seeds the 25 waiting claims in SQLite and serves the queue, full claim evidence and published policy wording. The health screen still shows backend availability.

Run `uv sync` and `npm install` from the repo root, then run `npm run dev`. SQLite defaults to `undercover.sqlite3`. Set `UNDERCOVER_DB` to use a different file.

The API records claim decisions, handler sign-offs and simulated payments. A payout over $1,000 cannot be paid before an eligible handler signs off.
