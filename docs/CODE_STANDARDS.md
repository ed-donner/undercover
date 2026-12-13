# Code standards

1. Keep it simple, do not overcomplicate.
2. Comments only when necessary.
3. Be concise: a short README and no emojis.
4. IMPORTANT: avoid overly defensive code. Handle exceptions only when necessary.
5. Use uv: ALWAYS `uv run`, NEVER `python3`.
6. TypeScript: strict mode, never `any`.

7. One module per concern, and one way to do each thing. In `agent/`: `api.py` holds every call to the backend and the base URL, `tools.py` every tool, `harness.py` the model, the middleware and the agents, and `claims.py` UnderCover's own rules. No other module builds a backend URL or opens an HTTP client. Modules do not reach into each other for helpers: a shared helper lives in the module it belongs to.
8. When a change does not fit the code as it stands, restructure first. Do not grow a module by accident, add a second way of doing something, or copy a helper.
9. Use the framework's own mechanisms before writing your own: in LangChain 1.x, `context_schema` with `ToolRuntime` for run state, and middleware for retries, limits, tool errors and checks; in FastAPI, request models in `backend/models.py`, not in the routes module.
10. Agent instructions give the agent a goal, what matters and the rules it must keep. They are not numbered step-by-step scripts: if steps must happen in a fixed order, write them as code.
