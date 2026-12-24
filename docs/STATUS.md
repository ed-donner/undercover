# Status

Pilot phases 1–2 are complete: SQLite persistence, allowlisted seed import for 25 claims, backend-owned instructions, read APIs, activity and transactional start/decision/sign-off/payment APIs. No dashboard trigger is being built.

`npm run check:python` passes: 24 tests, 99% coverage, including payment boundaries and concurrent payment requests.

Run `npm run dev` for the backend at http://localhost:8000 and the skeleton dashboard at http://localhost:5173. API documentation is at http://localhost:8000/docs. The database is `undercover.sqlite3` (override with `DATABASE_PATH`). Startup seeds it once. Test databases are isolated.

The claims agent and handler dashboard are next. No real payments or customer messages are sent.
