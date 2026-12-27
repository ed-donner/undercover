# Tech stack

- `backend/`: FastAPI and SQLite. Every API operation has an `operation_id`, a one-line docstring and no optional inputs. Paying a claim is a separate operation that takes the amount.
- `agent/`: two agents built with LangChain's `create_agent` on OpenRouter. The queue agent runs the queue with its own tools for the to-do list and for handing over a claim. The claim agent has one entry point that takes a claim id and a thread id, and works that one claim from a clean start. Retries, telling the model when a tool refuses and the check for missed claims are LangChain middleware, the claim and the run reach the tools through `context_schema` and `ToolRuntime`, and each agent has a step limit, with no other agent framework. Both agents reach claims, documents and their instructions only through the backend's API. They use `deepseek/deepseek-v4.1-flash` with low reasoning effort by default, or the model in the environment variable `MODEL_NAME` if set, such as `openrouter/free`.
- `dashboard/`: React, Vite and TypeScript.
- `e2e/`: Playwright tests.
- `data/`: the business data the backend starts from. The agent never sees `data/evals/`, which holds the answer key.

Python 3.12 with uv, all in the root `pyproject.toml`. Node 26. The OpenRouter key is `OPENROUTER_API_KEY` in `.env`.
