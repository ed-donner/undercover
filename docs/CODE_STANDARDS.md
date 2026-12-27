# Code standards

1. Keep it simple, do not overcomplicate. Simple means easy to read and to change, not the fewest files.
2. Always reuse code already written whenever possible. When a second module needs some code, move the code to the module whose job it is. Never import a helper from a module just because it happens to be there.
3. Comments only when necessary.
4. Be concise: a short README and no emojis.
5. IMPORTANT: avoid overly defensive code. Handle exceptions only when necessary.
6. Use uv: ALWAYS `uv run`, NEVER `python3`.
7. TypeScript: strict mode, never `any`.

## Structure

8. Each module has one job, which its name says and its docstring states. Dependencies run one way: an entry point uses the business logic, which uses the harness, the tools and the API client, and never the other way round. A module never reaches into another for something outside that module's job.
9. One client per service. Every call to the backend goes through one module, `agent/api.py` or `dashboard/src/api.ts`, with the base URL defined once and one function for each operation, named after its operation_id. No URLs or API paths anywhere else, except in tests.
10. Use the framework's own way of doing something before writing your own. That means FastAPI routers with a prefix, LangChain middleware for anything around a model or tool call, and `context_schema` with `ToolRuntime` for what a tool needs to know about its claim or run. Don't use closures or globals to hand state to tools.
11. Keep the agent in four parts:
    - `agent/api.py`: the backend.
    - `agent/harness.py`: the model, the middleware and the loop that runs an agent. It knows nothing about claims.
    - `agent/tools.py`: every tool.
    - `agent/claims.py`: UnderCover's own logic.
12. A test must be able to fail. A test that checks every route, tool or item in a list also checks that it found the ones it expects, so it can't pass on an empty list.

## Agent instructions

13. Give the agent its goal, the rules it works within and what to report, not a step-by-step script. When a step must happen, enforce it in code. The domain knowledge belongs in the documents the agent looks up, not copied into its instructions.
