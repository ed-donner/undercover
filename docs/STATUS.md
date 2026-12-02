# Status

Phase 1 is complete. FastAPI seeds the 25 waiting claims in SQLite and serves the queue, full claim evidence and published policy wording. The health screen still shows backend availability.

Run `uv sync` and `npm install` from the repo root, then run `npm run dev`. SQLite defaults to `undercover.sqlite3`. Set `UNDERCOVER_DB` to use a different file.
