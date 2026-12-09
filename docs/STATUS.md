# Status

The UnderCover claims pilot is complete:

- `backend/`: SQLite persistence and automatic seeding from `data/` (excluding `data/evals/` and `data/security/`), read APIs, claim lifecycle (`start`, `steps`, `decide`, `sign-off`), and separate `pay` endpoint enforcing handler sign-off for payouts over $1,000.00
- `agent/`: LangChain `create_agent` using backend API tools (`get_claim`, `get_policy`, `get_customer`, `get_policy_wording`, `record_decision`, `pay_claim`), step-by-step activity logging, and CLI runner (`uv run -m agent` and `uv run -m agent CLM-1001`)
- `dashboard/`: React + TypeScript handler workspace with queue status counts, filterable claims list, full claim detail (story, items, documents, policy, customer history), live step-by-step agent activity polling, handler sign-off for payouts over $1,000.00, read-only agent instructions and policy wording, and light/dark themes
- `e2e/`: Playwright end-to-end tests covering health, queue, claim detail, read-only instructions, dark mode, mobile layout, and the $1,000.00 sign-off gate

## Run

- `npm run dev` — starts the FastAPI backend (`http://127.0.0.1:8000`) and Vite dashboard (`http://localhost:5173`)
- `uv run -m agent` — processes every waiting claim in queue order
- `uv run -m agent CLM-1001` — processes one claim (`CLM-1001`)
- `npm run check` — runs Python (`ruff`, `pyright`, `pytest`), TypeScript (`prettier`, `eslint`, `tsc`, `vitest`), and Playwright (`e2e`) checks
