# Process

`uv sync` and `npm install` at the repo root install everything, including a git pre-commit hook. `npm run seed` rebuilds operational data, resets the work-coordination row and clears dispatch and evaluation history. `npm run dev` starts the backend, dashboard, AgentCore app and context MCP service. The backend and local agent app load `.env` from their entry points. The local AgentCore app listens on port 8080; `UNDERCOVER_AGENT_RUNTIME` makes the backend invoke a deployed Runtime instead. `npm run e2e` uses a local agent stand-in on port 8003, which receives the app URL and test API key and finishes assigned work. `npm run build` writes a static dashboard to `dashboard/dist`; when it exists, the backend also serves dashboard files and deep links. `npm run package:lambda` builds the app's Linux Python 3.12 zip in a temporary folder and reports its size; `npm run check:server` imports the backend, `npm run check:context` imports `context.server.handler`, and `npm run check:runtime` imports `agent.entrypoint` with only their respective `server`, `context` or `runtime` dependency groups.

`npm run check` runs every check:

- Python: ruff (lint and format), pyright, and pytest with 80% coverage
- TypeScript: ESLint, Prettier, tsc, and vitest with 80% coverage
- Playwright end-to-end tests
- Backend, context-service and AgentCore app imports in isolated environments with only their respective `server`, `context` and `runtime` dependency groups

Automated tests use stand-ins for the model, judge, Auth provider and AgentCore app; `npm run check` must pass with `.env` absent and must not call AWS, a model, Supabase Auth or the Gateway. Dispatches, evaluations and working improvement rounds reserve a shared database lease before agent invocation. Run, round and resumed-claim heartbeats refresh it once a minute; a new work start recovers records whose heartbeat is more than five minutes old. The live Runtime build acceptance is separate from automated checks and runs only after one `npm run seed`, with the default model, direct route and memory off. Seed clears local operational and evaluation history and restores configuration and recipe version 1.

The pre-commit hook runs the format, lint, type and unit test checks on every commit.

The app Lambda entry point is `backend.main.handler`, also exported as `backend.lambda_handler.handler` for compatibility. Its Mangum adapter has lifespan disabled, so Lambda does not seed the database. Local startup still seeds missing operational records. The app Lambda package contains backend code, runtime seed data, the dashboard build and server dependencies. The context service is a separate package rooted at `context/`, uses the `context` dependency group and exposes `context.server.handler` behind an `AWS_IAM` Function URL. The AgentCore app starts from `runtime/main.py` and is checked with the isolated `runtime` dependency group. The backend uses SQLAlchemy `NullPool` and disables psycopg prepared statements when `AWS_LAMBDA_FUNCTION_NAME` is set. Build and package checks are local; do not create AWS resources as part of them.

## Planning

When asked to plan, write the plan to the requested `docs/PLAN_<NAME>.md` (the pilot uses `docs/PLAN.md`) and write no code.

- Split the work into phases, usually 5 or 6, each building on the last.
- Give each phase detailed success criteria that you can verify yourself: tests that pass, commands and their output, API calls and their responses, and pages you check in the browser with the Playwright MCP server. Write each one as a checkbox.
- Then stop and wait until you are asked to implement the plan.

## Implementing

When asked to implement the plan, as in "Please implement the plan for the pilot", build every phase in order without stopping. For each phase:

1. Build it, with tests.
2. Check every success criterion and fix whatever fails.
3. Tick off its criteria in the plan being implemented and update `docs/STATUS.md`.
4. Commit. The pre-commit hook runs the checks; if it fails, fix the problem and commit again.

When the last phase is done, run `npm run check` and report the results.

## Rules

- Add tests with each change. Tests never call a model; use a stub model.
- Outside a plan, commit each change once you have checked it.
- Run `npm run check` before you hand work over.
- Never use `git commit --no-verify`.
- Never lower a threshold, turn off a rule or exclude a file to get a green run. If a rule looks wrong, stop and ask.
- Keep `docs/STATUS.md` up to date.
- Never push.
- Don't open `data/evals/` unless you're asked to.
- Everything must work on Windows: write `package.json` scripts as `uv run` commands or `.mjs` files.
