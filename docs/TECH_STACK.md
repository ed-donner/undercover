# Tech stack

- `backend/`: FastAPI and SQLite, indexing `data/policy_wording.md` and `data/claims_manual.md` by section and storing queue runs, to-do items, claim steps, failure attempts, and sign-off/payment gates. Every API operation has an `operation_id`, a one-line docstring and no optional inputs. Paying a claim is a separate operation that takes the amount.
- `agent/`: LangChain's `create_agent` with a queue coordinator (`agent/queue_agent.py`) and isolated per-claim helpers (`agent/claim_worker.py`). Uses `gemini-2.5-flash` via `ChatGoogleGenerativeAI` (`GEMINI_API_KEY`) by default, or the model in `MODEL_NAME` if set (including OpenRouter models such as `openrouter/free` or `deepseek/deepseek-v4.1-flash` via `OPENROUTER_API_KEY`). Reaches claims, guidance sections and its instructions only through the backend's API.
- `dashboard/`: React, Vite and TypeScript.
- `e2e/`: Playwright tests.
- `data/`: the business data the backend starts from. The agent never sees `data/evals/`, which holds the answer key.

Python 3.12 with uv, all in the root `pyproject.toml`. Node 26. API keys (`GEMINI_API_KEY`, `OPENROUTER_API_KEY`) and optional `MODEL_NAME` go in `.env`.
