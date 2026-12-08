# Status

The claims pilot, built in phases from `docs/PLAN.md`, and the agent's harness (`docs/HARNESS.md`), built from `docs/PLAN_HARNESS.md`.

## Built

- `backend/`: FastAPI and SQLite. The database (`UNDERCOVER_DB`, default `backend/undercover.db`) is seeded from `data/` on first start. Read routes for the queue, claims, policies, customers, the policy wording, the handlers and the agent's instructions (`backend/instructions/`: `queue.md` for running the queue, `claim.md` for working a claim). The policy wording and the claims manual can be read one numbered section at a time. Workflow routes to start a claim, record the agent's steps, record a decision, pay and sign off. Every claim is started as part of a run, which has a cap on the number of claims, a to-do list and a closing summary. A failed try puts a claim back in the queue; a second failure refers it to a handler. Steps from every try stay on the claim. A payout over $1,000 cannot be paid until a handler signs off.
- `agent/`: the UnderCover Agent, on LangChain's `create_agent`. The queue agent (`agent/queue_agent.py`) works the queue in one run: it plans a to-do list the dashboard can show, hands each claim to a claim agent with `work_claim`, retries a claim that comes back to the queue, and finishes with a summary. Before it finishes, a middleware check (`agent/middleware.py`) sends it back to any waiting claim it missed within its cap. The claim agent, `run(claim_id, thread_id)`, works one claim from a clean start. It reads its instructions and the claim, policy and customer through the API, looks up the sections of the policy wording and the claims manual it needs, records its decision and pays approved claims. Each step it takes is posted to the backend, and each section it reads as a `read` step. Failed model and tool calls are retried twice. `attempt_claim` (`agent/attempt.py`) makes one try at a claim: it starts the claim, and if the agent fails or ends without a decision, the claim goes back in the queue, and after a second failure it is referred to a handler.
- `dashboard/`: React and Vite in the UnderCover brand, light and dark. The queue, with each claim's state and counts by state, and the current run: its to-do list, each item to do, in progress, done or left for a handler, and its summary when it finishes; each claim in full with the agent's decision, reasons, the sections it read and its steps as it works, and sign-off for payouts over $1,000; and the agent's instructions for running the queue and for working a claim, read only. Pages refresh every two seconds.
- `e2e/`: Playwright tests of the queue, a claim, the instructions, a decision, the sign-off flow, a run's to-do list and summary, and the sections the agent read. They run their own backend on port 8001 and dashboard on port 5174, on a freshly seeded `e2e/e2e.db`, so they never touch the dev database or call a model.

## Commands

- `npm run dev`: start the backend on port 8000 and the dashboard on port 5173
- `uv run -m backend.seed`: reset the database to the records in `data/`, recreating its tables (run it after pulling a change to the tables)
- `uv run -m agent`: run the queue agent on every waiting claim (needs the backend running)
- `uv run -m agent --cap 5`: run the queue agent on at most five claims, leaving the rest waiting
- `uv run -m agent CLM-1001`: work one claim, trying once more if it fails
- `npm run check`: every check, including the end-to-end tests

The agent uses `deepseek/deepseek-v4.1-flash` on OpenRouter with low reasoning effort, or the model in `MODEL_NAME`, such as `openrouter/free`.
