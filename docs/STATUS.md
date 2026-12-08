# Status

Phase 1 of the pilot is complete:

- `backend/`: SQLite schema and automatic seeding from `data/` (excluding `data/evals/` and `data/security/`), plus read APIs for `/api/health`, `/api/claims`, `/api/claims/{claim_id}`, `/api/policies/{policy_id}`, `/api/customers/{customer_id}`, `/api/policy-wording`, `/api/agent/instructions`, and `/api/handlers`
- `agent/`: starter entry point `run(claim_id, thread_id)`
- `dashboard/`: starter page checking `/api/health`
- `e2e/`: health check test

## Run

- `npm run dev` — starts the FastAPI backend (`http://127.0.0.1:8000`) and Vite dashboard (`http://localhost:5173`)
- `npm run check` — runs Python, TypeScript, and Playwright checks
