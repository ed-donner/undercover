# Process

`uv sync` and `npm install` at the repo root install everything, including a git pre-commit hook. `npm run dev` starts the backend, dashboard, durable claim-agent service, Copilot service and context service.

`npm run check` runs every check:

- Python: ruff (lint and format), pyright, and pytest with 80% coverage
- TypeScript: ESLint, Prettier, tsc, and vitest with 80% coverage
- Isolated server, context and AgentCore Runtime package checks, including the Copilot entrypoint and per-runtime IAM scopes
- Cypress component and Playwright end-to-end tests

The end-to-end profile uses an in-memory SQLite database, the scripted agent,
and a stand-in service configuration. It must not reach Supabase, Langfuse or
an external model. Real-model validation is separate: reseed Supabase first
and cap the run at five claims.

Lambda validation uses `npm run build`, `npm run check:server` and
`npm run package:lambda`; the package command is Windows-safe and reports the
zip size against Lambda's 50 MiB limit.

`npm run check:runtime` builds the CDK code and tests the staged Runtime
package and synthesized policies offline. These checks do not prove AWS
permissions or index compatibility; live deployment and resource changes
require the student's authorization.

The local Copilot listens only on `127.0.0.1:8081`; unlike the claim agent,
it has no app API key. The backend sends the authenticated handler bearer in
the operation payload. Runtime uses the conversation ID as its session ID
and the saved PostgreSQL graph thread ID; only the documented session
lifecycle conflict may be retried. Never replay an invocation with uncertain
delivery.

Before deploying the capability changes, quiesce existing workers and memory
readers and resolve any uncertain work delivery. Coordinate the backend schema
and API, Gateway payment target schema, and agent/Runtime versions as one
rollout; do not run old and new workers or readers together. Memory publication
fencing and compatibility with legacy memory remain under integration, so
assess and verify any migration before turning readers back on. Gateway,
S3 and S3 Vectors behavior has not been validated live on AWS.

The pre-commit hook runs the format, lint, type and unit test checks on every commit.

## Planning

When asked to plan, as in "Please plan the pilot", write the plan to `docs/PLAN.md` and write no code.

- Split the work into phases, usually 5 or 6, each building on the last.
- Eash phase should have it's own list of step by step todo items to complete.
- Give each phase detailed success criteria that you can verify yourself: tests that pass, commands and their output, API calls and their responses, and pages you check in the browser with the Playwright MCP server. Write each one as a checkbox.
- Then stop and wait until you are asked to implement the plan.

## Implementing

When asked to implement the plan, as in "Please implement the plan for the pilot", build every phase in order without stopping. For each phase:

1. Build it, with tests.
2. Check every success criterion and fix whatever fails.
3. Tick off its criteria in `docs/PLAN.md` and update `docs/STATUS.md`.
4. Commit. The pre-commit hook runs the checks; if it fails, fix the problem and commit again.

When the last phase is done, run `npm run check` and report the results.

## Rules

- Add tests with each change. Tests never call a model; use a stub model. Langfuse tests use a stub client and assert that prompts, messages, tool arguments/results, customer/claim content and credentials are not emitted. The tests should cover normal cases, edge cases and extreme cases (for example a large number that leads to type overflowing).
- Outside a plan, commit each change once you have checked it.
- Run `npm run check` before you hand work over.
- Never use `git commit --no-verify`.
- Use pre-commit hooks to run both python and typescript tests and reject the commit if there are failing tests.
- Never lower a threshold, turn off a rule or exclude a file to get a green run. If a rule looks wrong, stop and ask.
- Keep `docs/STATUS.md` up to date.
- Never push.
- Don't open `data/evals/` unless you're asked to.
- Everything must work on Windows: write `package.json` scripts as `uv run` commands or `.mjs` files.
- Durable claim progress is checkpointed synchronously. A sign-off commits the
  payment and final claim status in the backend transaction; no second payment
  call is dispatched after sign-off.
