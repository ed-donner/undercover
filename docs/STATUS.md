# Status

Phases 1–4 of the pilot are complete:

- `backend/`: SQLite store, seed loader, read APIs, claim lifecycle (`start`, `steps`, `decide`, `sign-off`), and separate `pay` endpoint blocking payouts over $1,000.00 until handler sign-off
- `agent/`: LangChain `create_agent` using backend API tools (`get_claim`, `get_policy`, `get_customer`, `get_policy_wording`, `record_decision`, `pay_claim`), step-by-step trace logging, and CLI runner (`uv run -m agent` / `uv run -m agent CLM-1001`)
- `dashboard/`: React + TypeScript handler workspace showing queue status counts, filterable claims list, claim detail with story/items/documents/policy/customer history, live step-by-step agent activity polling, handler sign-off for payouts over $1,000.00, read-only agent instructions & policy wording, and light/dark surfaces
- `e2e/`: health check test (to be expanded in Phase 5)

## Run

- `npm run dev` — starts the FastAPI backend (`http://127.0.0.1:8000`) and Vite dashboard (`http://localhost:5173`)
- `uv run -m agent` — processes every waiting claim in queue order
- `uv run -m agent CLM-1001` — processes one claim (`CLM-1001`)
- `npm run check` — runs Python, TypeScript, and Playwright checks
