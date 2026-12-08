# Tech stack

- `backend/`: FastAPI and SQLite. Every API operation has an `operation_id`, a one-line docstring and no optional inputs. Paying a claim is a separate operation that takes the amount. The backend keeps the rules a run depends on: the cap, putting a failed claim back in the queue, and leaving it for a handler after a second failure.
- `agent/`: two agents on LangChain's `create_agent` on OpenRouter, with no other agent framework. The queue agent, `work_queue(cap)`, works the queue in one run with its own tools and a to-do list, and hands each claim to the claim agent, `run(claim_id, thread_id)`, which works one claim from a clean start. Reliability comes from LangChain's middleware (`ModelRetryMiddleware`, `ToolRetryMiddleware`, `ModelCallLimitMiddleware`) and one of our own, the check for missed claims. The agents reach claims, the documents and their instructions only through the backend's API. They use `deepseek/deepseek-v4.1-flash` with low reasoning effort by default, or the model in the environment variable `MODEL_NAME` if set, such as `openrouter/free`.
- `dashboard/`: React, Vite and TypeScript.
- `e2e/`: Playwright tests.
- `data/`: the business data the backend starts from. The agent never sees `data/evals/`, which holds the answer key.

Python 3.12 with uv, all in the root `pyproject.toml`. Node 26. The OpenRouter key is `OPENROUTER_API_KEY` in `.env`.
