# Status

Pilot phases 1–3 are complete: SQLite persistence, allowlisted seed import for 25 claims, backend-owned instructions, read APIs, activity and transactional start/decision/sign-off/payment APIs. No dashboard trigger is being built.

`npm run check:python` passes: 39 tests, 99% coverage, including payment boundaries and concurrent payment requests.

Run `npm run dev` for the backend at http://localhost:8000 and the skeleton dashboard at http://localhost:5173. API documentation is at http://localhost:8000/docs. The database is `undercover.sqlite3` (override with `DATABASE_PATH`). Startup seeds it once. Test databases are isolated.

The API-only LangChain agent is implemented. With the backend running and `OPENROUTER_API_KEY` in `.env`, use `uv run -m agent CLM-1001` for one waiting claim, or `uv run -m agent` for every waiting claim sequentially in source order. Each run gets a unique thread ID. Already started/completed claims are skipped by queue mode. `MODEL_NAME` optionally overrides the default model; `BACKEND_URL` optionally overrides the local backend URL.

The backend persists decisions and activity. Failed runs stay in progress for investigation, with visible failure activity when the backend is reachable. Queue mode continues after failures and exits nonzero. Abrupt termination can prevent a final failure event. No automatic retry is provided.

The handler dashboard is next. Stub tests verify tool flow and calculation transmission, not live model accuracy. No real payments or customer messages are sent.
