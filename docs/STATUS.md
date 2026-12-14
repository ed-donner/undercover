# Status

Harness Phases 1–4 are complete:

- `backend/`: SQLite store with indexed `policy_wording` and `claims_manual` sections, queue run & to-do persistence, retry/failure tracking (`attempts`, `left_for_handler`), duplicate decision/payment guards, `uv run -m backend.seed` reset, and `gemini-2.5-flash` default config (`MODEL_NAME` override)
- `agent/`: queue coordinator (`agent/queue_agent.py`) with live to-do list, `--cap` support, missed-claim verification, and isolated `run_claim` helpers (`agent/claim_worker.py`) using selective guidance lookup (`list_sections`, `read_section`, `search_guidance`)
- `dashboard/`: React + TypeScript handler workspace with live agent run to-do list, `Left for handler` status/filter, `Sections read` per claim, and both read-only queue and claim instructions
- `e2e/`: pilot Playwright tests (to be updated in Phase 5)

## Run

- `npm run dev` — starts the FastAPI backend (`http://127.0.0.1:8000`) and Vite dashboard (`http://localhost:5173`)
- `uv run -m backend.seed` — resets and reseeds the SQLite database from `data/`
- `uv run -m agent` — processes every waiting claim in queue order
- `uv run -m agent --cap 5` — processes up to 5 waiting claims and leaves the rest waiting
- `uv run -m agent CLM-1001` — processes one claim (`CLM-1001`)
- `npm run check` — runs Python, TypeScript, and Playwright checks
