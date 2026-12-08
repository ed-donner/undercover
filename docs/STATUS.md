# Status

Phases 1–3 of the pilot are complete:

- `backend/`: SQLite store, seed loader, read APIs, claim lifecycle (`start`, `steps`, `decide`, `sign-off`), and separate `pay` endpoint blocking payouts over $1,000.00 until handler sign-off
- `agent/`: LangChain `create_agent` using backend API tools (`get_claim`, `get_policy`, `get_customer`, `get_policy_wording`, `record_decision`, `pay_claim`), step-by-step trace logging, and CLI runner (`uv run -m agent` / `uv run -m agent CLM-1001`)
- `dashboard/`: starter page checking `/api/health`
- `e2e/`: health check test

## Run

- `npm run dev` — starts the FastAPI backend (`http://127.0.0.1:8000`) and Vite dashboard (`http://localhost:5173`)
- `uv run -m agent` — processes every waiting claim in queue order
- `uv run -m agent CLM-1001` — processes one claim (`CLM-1001`)
- `npm run check` — runs Python, TypeScript, and Playwright checks
