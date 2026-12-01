# Tech stack

- `backend/`: FastAPI and SQLite (in WAL mode). Every API operation has an `operation_id`, a one-line docstring and no optional inputs. Paying a claim is a separate operation that takes the amount. The policy wording and the claims manual are split into sections the agent looks up by id.
- `agent/`: two agents, each LangChain's `create_agent` on OpenRouter with LangChain's own middleware, and no other agent framework. The queue agent, `run_queue(cap)`, plans a run as a to-do list and hands each claim to a fresh claim agent, five at a time. The claim agent, `run_claim(claim_id, thread_id)`, decides one claim, after a detective (one model call, without reasoning) has chosen the sections of the wording and the manual it needs. Both reach claims and their instructions only through the backend's API. The harness around them: model retry, tool retry and a model call limit (LangChain middleware), a check for missed claims (our own middleware), the cap and the to-do ticks (code around the tools), and the backend's rules for failures and for deciding and paying once. They use `deepseek/deepseek-v4.1-flash` with low reasoning effort by default, or the model in the environment variable `MODEL_NAME` if set, such as `openrouter/free`.
- `dashboard/`: React, Vite and TypeScript.
- `e2e/`: Playwright tests.
- `data/`: the business data the backend starts from. The agent never sees `data/evals/`, which holds the answer key; the backend reads it only to score decided claims for the dashboard. Costs are converted to euros at the European Central Bank's daily reference rate.

Python 3.12 with uv, all in the root `pyproject.toml`. Node 26. The OpenRouter key is `OPENROUTER_API_KEY` in `.env`.
