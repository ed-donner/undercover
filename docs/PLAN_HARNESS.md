# Harness Plan: UnderCover Queue Agent & Claims Manual

This plan implements [HARNESS.md](HARNESS.md) on top of the finished pilot while following [TECH_STACK.md](TECH_STACK.md), [CODE_STANDARDS.md](CODE_STANDARDS.md), [BRAND.md](BRAND.md), and [PROCESS.md](PROCESS.md).

Scope and rules:
- Build the queue agent, to-do list, fresh claim-handler helper, selective document lookup, and retry/recovery directly into `backend/`, `agent/`, and `dashboard/` using LangChain `create_agent` without adding another agent framework.
- Default model becomes `gemini-2.5-flash` via `ChatGoogleGenerativeAI` (`GEMINI_API_KEY` / `GOOGLE_API_KEY`); `MODEL_NAME` continues to override it (supporting both Gemini model names and OpenRouter model IDs such as `openrouter/free` or `google/gemini-4-hydrogen`).
- Keep all pilot rules intact (sign-off required over `$1,000.00`, backend blocks payment before sign-off, never open or expose `data/evals/`).
- Every backend endpoint has an `operation_id`, a one-line docstring, and no optional inputs.
- All automated tests use `StubModel` and never call a real LLM. Any live verification reseeds first and caps the run at 5 claims.

---

## Phase 1: Backend Document Index, Run/To-Do Store, Failure Tracking, and Model Default

Extend SQLite and the backend API to serve indexed sections of `policy_wording.md` and `claims_manual.md`, track queue runs and live to-do lists, handle claim failure retries (`waiting` vs `left_for_handler`), prevent duplicate decisions/payments, and switch the default model.

### Work
- Update `backend/db.py`:
  - Add `attempts INTEGER NOT NULL DEFAULT 0` and `failure_reason TEXT` to `claims`, and support status `left_for_handler`.
  - Add `document_sections` (`doc_name TEXT NOT NULL, section_id TEXT NOT NULL, title TEXT NOT NULL, content TEXT NOT NULL, position INTEGER NOT NULL, PRIMARY KEY (doc_name, section_id)`).
  - Add `agent_runs` (`run_id TEXT PRIMARY KEY, cap INTEGER NOT NULL, status TEXT NOT NULL, summary TEXT, started_at TEXT NOT NULL, finished_at TEXT`) and `run_todos` (`id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, position INTEGER NOT NULL, claim_id TEXT NOT NULL, title TEXT NOT NULL, status TEXT NOT NULL, note TEXT NOT NULL`).
- Update `backend/seed.py`:
  - Parse `data/policy_wording.md` and `data/claims_manual.md` into `document_sections` by `##` headings (plus intro section when present).
  - Store both `queue_instructions` and `claim_instructions` in `settings` (written strictly from `policy_wording.md` and `claims_manual.md`, never `data/evals/`).
  - Add `reset_database()` and `if __name__ == "__main__":` CLI entry point so `uv run -m backend.seed` cleanly resets and reseeds the SQLite database.
- Update `backend/queries.py` (`DEFAULT_MODEL = "gemini-2.5-flash"`):
  - Extend `AgentInstructionsResponse` to return `queue_instructions`, `claim_instructions`, `model`, and `payout_approval_limit`.
  - Add query helpers for listing sections, reading one section, searching sections (`LIKE` / keyword scoring across `title` and `content`), and fetching the latest run with its `run_todos` (`GET /api/runs/current`).
- Update `backend/mutations.py` and `backend/main.py` (no optional inputs on any route):
  - `GET /api/documents/{doc_name}/sections` (`list_document_sections`)
  - `GET /api/documents/{doc_name}/sections/{section_id}` (`get_document_section`)
  - `POST /api/documents/search` (`search_documents`, body `{ "query": str }`)
  - `POST /api/runs` (`create_run`, body `{ "cap": int, "target_claim_id": str }`)
  - `PUT /api/runs/{run_id}/todos` (`replace_run_todos`, body `{ "todos": list[RunTodoInput] }`)
  - `POST /api/runs/{run_id}/finish` (`finish_run`, body `{ "summary": str }`)
  - `GET /api/runs/current` (`get_current_run`)
  - `POST /api/claims/{claim_id}/fail` (`fail_claim`, body `{ "reason": str }`) — increments `attempts`; if `attempts < 2`, sets `status = 'waiting'`; if `attempts >= 2`, sets `status = 'left_for_handler'` and stores `failure_reason`.
  - Guard `begin_claim` (`start_claim`) and `save_decision` (`decide_claim`) to return `409` if a claim is already `decided`, `waiting_for_sign_off`, `left_for_handler`, or `paid`.
- Expand `backend/tests/test_api.py` to test section listing/reading/searching, `uv run -m backend.seed` reset, run & to-do persistence, 1st-failure requeue, 2nd-failure `left_for_handler`, and duplicate decision/payment blocking.

### Success Criteria
- [x] `uv run pytest backend/tests -q` passes with >= 80% coverage on `backend/`.
- [x] `uv run ruff format --check && uv run ruff check && pyright` passes with 0 errors.
- [x] `GET /api/documents/claims_manual/sections` lists all 14 numbered sections (plus overview) of `data/claims_manual.md`, and `POST /api/documents/search` with `{"query": "wild animal"}` returns Section 7.
- [x] Calling `POST /api/claims/CLM-1001/start` then `POST /api/claims/CLM-1001/fail` once resets `CLM-1001` to `waiting` (`attempts=1`); calling `start` then `fail` a second time moves `CLM-1001` to `left_for_handler` (`attempts=2`).
- [x] Calling `POST /api/claims/CLM-1001/start` or `decide` on an already `decided` claim returns `409`.
- [x] `GET /api/agent/instructions` returns `model == "gemini-2.5-flash"` (when `MODEL_NAME` is unset) along with non-empty `queue_instructions` and `claim_instructions`.

---

## Phase 2: Fresh Claim-Handler Helper with Selective Manual & Wording Lookup

Build the isolated per-claim helper (`agent/claim_worker.py`) using `create_agent` so each claim starts with a clean context, looks up only the needed sections of the policy wording and claims manual, logs every section read, and cleanly handles failures.

### Work
- Extract shared HTTP helper, `model()` (updated to `DEFAULT_MODEL = "gemini-2.5-flash"` via `ChatGoogleGenerativeAI` when using a Gemini model name, or OpenRouter `ChatOpenAI` when `MODEL_NAME` specifies an OpenRouter model ID), and `StepRecorder` into `agent/client.py` (or keep `agent/main.py` as the public entry point exporting `run`, `model`, `backend`).
- Build the claim-handler tools calling the backend API:
  - `get_claim(claim_id: str)`
  - `get_policy(policy_id: str)`
  - `get_customer(customer_id: str)`
  - `list_sections(doc_name: Literal["policy_wording", "claims_manual"])`
  - `read_section(doc_name: Literal["policy_wording", "claims_manual"], section_id: str)` — logs a `read` step (`summary="Read <doc_name> <section_id>"`, `detail=<section title>`) so the dashboard can show every section read.
  - `search_guidance(query: str)` — searches both documents via `POST /api/documents/search` and logs the query.
  - `record_decision(claim_id, decision, payout, rationale, policy_section)`
  - `pay_claim(claim_id, amount)`
- Wrap `run_claim(claim_id: str, thread_id: str, llm: BaseChatModel | None = None)`:
  - Calls `POST /api/claims/{claim_id}/start` and fetches `claim_instructions`.
  - Runs a fresh `create_agent` instance with `ModelRetryMiddleware` (or bounded retry on transient model/network errors) so previous claims never bleed into the context.
  - On unhandled failure before a decision is saved (or if the agent finishes without calling `record_decision`), calls `POST /api/claims/{claim_id}/fail` so the claim never stays `in_progress`, and returns a structured one-line error status without crashing the caller.
- Add unit tests in `agent/tests/` using `StubModel` and `TestClient(app)` covering selective manual/wording reads, section-read step logging, `ModelRetryMiddleware` / failure recovery to `waiting`, and 2nd failure to `left_for_handler`.

### Success Criteria
- [x] `uv run pytest agent/tests -q` passes with >= 80% coverage using `StubModel`.
- [x] Running `run_claim` on a claim never puts the full `policy_wording.md` or `claims_manual.md` in the system prompt; lookups go through `list_sections`, `read_section`, and `search_guidance`.
- [x] Every `read_section` call appears in `GET /api/claims/{claim_id}` `steps` with document and section title.
- [x] If the `StubModel` raises or exits without calling `record_decision`, `CLM-1001` moves back to `waiting` after attempt 1 and to `left_for_handler` after attempt 2, never staying `in_progress`.

---

## Phase 3: Queue Agent, To-Do List, Cap, and Missed-Claim Verification

Build the outer queue agent (`agent/queue_agent.py`) and update `agent/__main__.py` so one run works the queue (or up to `--cap N`, or a single named claim), manages a live to-do list, delegates each claim to a fresh helper, retries failed claims once, and checks for missed waiting claims before finishing.

### Work
- Build queue-agent tools calling the backend API:
  - `list_waiting_claims()` — returns waiting claims in queue order (`claim_id`, `claim_type`, `amount_claimed`, `attempts`).
  - `update_todos(todos: list[dict[str, str]])` — saves the current run's to-do list (`claim_id`, `title`, `status` in `to_do | in_progress | done | left_for_handler`, `note`) via `PUT /api/runs/{run_id}/todos`.
  - `work_claim(claim_id: str)` — delegates one claim to a fresh claim helper (`run_claim`) and returns a single-line summary (`claim_id`, decision, payout, status, or failure reason). Never decides or pays an already decided/paid claim.
- Implement `run_queue(cap: int = 0, target_claim_id: str = "", llm: BaseChatModel | None = None, claim_llm: BaseChatModel | None = None)`:
  - Creates a run via `POST /api/runs`.
  - Invokes the queue agent (`create_agent`) with `queue_instructions` and a goal stating either the cap `N`, all waiting claims, or the single target claim.
  - Enforces a safety check before `POST /api/runs/{run_id}/finish`: checks `list_waiting_claims()` within the remaining cap (when the queue agent missed any waiting claim in scope, prompts/runs the missed claim or updates the run) and ensures no claim is left `in_progress`.
- Update `agent/__main__.py` with `argparse` supporting:
  - `uv run -m agent` (all waiting claims)
  - `uv run -m agent --cap 5` (at most 5 claims)
  - `uv run -m agent CLM-1001` (one named claim)
- Add `StubModel` tests in `agent/tests/` covering every behavior named in `HARNESS.md`:
  - To-do list stored and updated (`to_do` -> `in_progress` -> `done` / `left_for_handler`)
  - `--cap 2` works 2 claims and leaves remaining claims `waiting`
  - One failing claim does not stop the queue run
  - A claim that fails once returns to `waiting` and is retried
  - A claim that fails twice is marked `left_for_handler`
  - Missed waiting claim within the cap is caught and worked before finishing
  - No claim is decided or paid twice

### Success Criteria
- [x] `npm run check:python` passes with >= 80% coverage across `backend/` and `agent/`.
- [x] All 7 queue-agent behaviors listed above pass with deterministic `StubModel` tests in `agent/tests/`.
- [x] `uv run -m agent --help` prints usage for `[claim_id]` and `--cap`.

---

## Phase 4: Dashboard Updates (To-Do List, `left_for_handler`, Sections Read, Dual Instructions)

Update the React + TypeScript dashboard following [BRAND.md](BRAND.md) so handlers can watch the queue agent's live to-do list, inspect `left_for_handler` claims, see which manual/wording sections the agent read per claim, and read both sets of agent instructions.

### Work
- Update `dashboard/src/api.ts`:
  - Add `"left_for_handler"` to `ClaimStatus`, `attempts` and `failure_reason` to `ClaimDetail`, and types + `fetchCurrentRun()` for `GET /api/runs/current`.
  - Update `AgentInstructions` type for `queue_instructions` and `claim_instructions`.
- Update `dashboard/src/index.css` & `dashboard/src/components/QueuePanel.tsx` & `dashboard/src/App.tsx`:
  - Add a **Current run to-do list** panel on the queue page showing the active/latest run status, summary, and each to-do item (`to_do`, `in_progress`, `done`, `left_for_handler`) with Brand status badges.
  - Add `Left for handler` summary card, filter pill, and badge (`#EF476F` Raspberry).
  - Poll `/api/runs/current`, `/api/claims`, and selected `/api/claims/{claim_id}` every 2 seconds while a run is `in_progress` or any claim is `in_progress`.
- Update `dashboard/src/components/ClaimDetailPanel.tsx`:
  - Show a **Sections read** list on each claim extracted from `read` steps (`read_section` calls), plus `failure_reason` when `status === "left_for_handler"`.
- Update `dashboard/src/components/InstructionsPanel.tsx`:
  - Display both **Queue instructions (read only)** and **Claim handler instructions (read only)** alongside the active model (`gemini-2.5-flash` by default) and `$1,000.00` threshold.
- Update `dashboard/src/App.test.tsx` to cover the to-do list panel, `left_for_handler` filtering/detail, sections read display, and dual instructions view.

### Success Criteria
- [x] `npm run check:ts` passes (Prettier, ESLint with 0 errors/warnings, `tsc`, and `vitest` >= 80% coverage).
- [x] Dashboard tests cover to-do list statuses (`to_do`, `in_progress`, `done`, `left_for_handler`), sections read, and both read-only instruction blocks.
- [x] UI adheres to [BRAND.md](BRAND.md) (no `any`, US spelling, `$1,250.00` formatting, no exclamation marks).

---

## Phase 5: Documentation Sync and End-to-End Tests

Bring `docs/SPEC.md`, `docs/TECH_STACK.md`, and `docs/STATUS.md` up to date, and expand `e2e/` Playwright tests to verify the new harness features end-to-end.

### Work
- Update `docs/SPEC.md`: move the claims manual out of "Not for now" and reflect that decisions follow both the policy wording and claims manual, and failed claims after two attempts are marked `left_for_handler`.
- Update `docs/TECH_STACK.md`: reflect `gemini-2.5-flash` (`MODEL_NAME` override for OpenRouter or other models), selective document lookup from `data/claims_manual.md` and `data/policy_wording.md`, and the queue agent + claim helper structure.
- Update `docs/STATUS.md` with the new architecture and commands (`uv run -m backend.seed`, `uv run -m agent --cap 5`, `uv run -m agent`, `uv run -m agent CLM-1001`).
- Expand `e2e/dashboard.spec.ts` to test:
  - Creating a run with to-do items (`to_do`, `done`, `left_for_handler`), displaying the to-do list on the queue page, filtering `Left for handler`, inspecting `Sections read` on a claim, and viewing both `Queue instructions` and `Claim handler instructions`.

### Success Criteria
- [x] `npm run check:ts` passes with zero ESLint/Prettier/tsc errors on `e2e/` and `dashboard/`.
- [x] `e2e/` Playwright tests pass with zero localhost console or page errors.
- [x] `docs/SPEC.md`, `docs/TECH_STACK.md`, and `docs/STATUS.md` match the implemented system accurately.

---

## Phase 6: Full Quality Gate and Capped Live Trial

Run the complete automated check suite, reseed the database, and verify a live 5-claim capped run end-to-end.

### Work
- Run `npm run check` (`check:python`, `check:ts`, `e2e`) and verify exit code `0`.
- Reseed with `uv run -m backend.seed`.
- Run a live capped trial (`uv run -m agent --cap 5`) against the running backend (using `gemini-2.5-flash` with `GEMINI_API_KEY`, or `MODEL_NAME` from `.env` if set), and verify the dashboard / API state:
  - Current run to-do list shows 5 items completed/handled and summary written.
  - 5 claims processed with recorded steps including `read_section` lookups; the remaining 20 claims remain `waiting`.
- Commit all ticked-off `docs/PLAN_HARNESS.md` and `docs/STATUS.md` updates.

### Success Criteria
- [x] `npm run check` exits `0` with >= 80% coverage in both Python and TypeScript.
- [x] `uv run -m backend.seed` resets the SQLite database to 25 `waiting` claims and zero runs.
- [x] Live `uv run -m agent --cap 5` processes 5 claims, records sections read and to-do list progress, and leaves 20 claims `waiting` (verified via API/dashboard).
- [x] `git status` shows no unintended files, no edits to `data/evals/`, and no `--no-verify` commits.
