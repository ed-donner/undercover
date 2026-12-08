# Status

Phases 1 and 2 of the pilot are complete:

- `backend/`: SQLite store, seed loader, read APIs, claim lifecycle (`start`, `steps`, `decide`, `sign-off`), and separate `pay` endpoint blocking payouts over $1,000.00 until handler sign-off
- `agent/`: starter entry point `run(claim_id, thread_id)`
- `dashboard/`: starter page checking `/api/health`
- `e2e/`: health check test

## Run

- `npm run dev` — starts the FastAPI backend (`http://127.0.0.1:8000`) and Vite dashboard (`http://localhost:5173`)
- `npm run check` — runs Python, TypeScript, and Playwright checks
