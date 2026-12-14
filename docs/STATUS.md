# Status

The UnderCover claims harness is complete:

- `backend/`: SQLite store with indexed `policy_wording` and `claims_manual` sections, queue run & to-do persistence, retry/failure tracking (`attempts`, `left_for_handler`), duplicate decision/payment guards, `uv run -m backend.seed` reset, and `gemini-2.5-flash` default config (`MODEL_NAME` override)
- `agent/`: queue coordinator (`agent/queue_agent.py`) with live to-do list, `--cap` support, missed-claim verification, and isolated `run_claim` helpers (`agent/claim_worker.py`) using selective guidance lookup (`list_sections`, `read_section`, `search_guidance`)
- `dashboard/`: React + TypeScript handler workspace with live agent run to-do list, `Left for handler` status/filter, `Sections read` per claim, handler sign-off over `$1,000.00`, and both read-only queue and claim instructions
- `e2e/`: Playwright end-to-end tests covering health, queue, to-do list, sections read, `left_for_handler`, dual read-only instructions, dark mode, mobile layout, and the `$1,000.00` sign-off gate

## Run

- `npm run dev` — starts the FastAPI backend (`http://127.0.0.1:8000`) and Vite dashboard (`http://localhost:5173`)
- `uv run -m backend.seed` — resets and reseeds the SQLite database from `data/`
- `uv run -m agent` — processes every waiting claim in queue order
- `uv run -m agent --cap 5` — processes up to 5 waiting claims and leaves the rest waiting
- `uv run -m agent CLM-1001` — processes one claim (`CLM-1001`)
- `npm run check` — runs Python (`ruff`, `pyright`, `pytest`), TypeScript (`prettier`, `eslint`, `tsc`, `vitest`), and Playwright (`e2e`) checks
