# My Week 1 Day 5 plans

Built the harness in five phases, each leaving `npm run check` green.

**Phase 1 — Claims manual tool.** Added `GET /api/claims-manual` and `GET /api/claims-manual/{section_id}` to serve the manual section by section. Added a seventh agent tool, `get_manual_section`, and updated the instructions to tell the agent which sections to read and when.

**Phase 2 — Run tracking.** Added `runs` and `run_items` tables plus five new endpoints: `POST /api/runs`, `GET /api/runs/current`, `POST /api/runs/{run_id}/items`, `PUT /api/runs/{run_id}/items/{claim_id}` and `POST /api/claims/{claim_id}/reset`. The contract test caught optional fields on the request bodies early.

**Phase 3 — Queue orchestration and cap.** Rewrote `__main__.py` to parse `--cap N`, create a run, build a to-do list and work the batch. The tricky bit: separating the no-print `_run_claim` from the printing `work` so the results list builds cleanly.

**Phase 4 — Resilience.** Added `_work_with_retry`: resets the claim and retries on a first failure, marks the item `for_handler` on a second. A claim with a decision despite an exception is treated as done without retry. Added a final pass to re-process any `todo` items left in the run after the main loop.

**Phase 5 — Dashboard and docs.** Added Run/RunItem types, the current run table on QueuePage, two-section InstructionsPage. Updated SPEC, TECH_STACK and STATUS.

Three bugs caught by `npm run check`:
1. Type alias before import block → moved after imports (ruff).
2. `ORDER BY created_at DESC` ambiguous for same-second runs → fixed with `ORDER BY rowid DESC`.
3. Optional fields on `RunIn`/`RunItemUpdate` broke the contract test → removed all defaults.
