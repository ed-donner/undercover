# Process

`uv sync` and `npm install` at the repo root install everything, including a git pre-commit hook. `npm run dev` starts the backend and the dashboard.

`npm run check` runs every check:

- Python: ruff (lint and format), pyright, and pytest with 80% coverage
- TypeScript: ESLint, Prettier, tsc, and vitest with 80% coverage
- Playwright end-to-end tests

The pre-commit hook runs the format, lint, type and unit test checks on every commit.

These checks can't tell whether the code is well organized. Green checks are not enough: work is done when it also passes the review below.

## Planning

When asked to plan, as in "Please plan the pilot", write the plan to `docs/PLAN.md` and write no code.

- Split the work into phases, usually 5 or 6, each building on the last.
- Say how the code will be organized when the work is done: the modules each phase adds or changes, the job of each, and which uses which, following `docs/CODE_STANDARDS.md`. A phase never puts code somewhere only because it is convenient for that phase.
- Give each phase detailed success criteria that you can verify yourself: tests that pass, commands and their output, API calls and their responses, and pages you check in the browser with the Playwright MCP server. Write each one as a checkbox. The last criterion of every phase is that its diff passes the review.
- Then stop and wait until you are asked to implement the plan.

## Implementing

When asked to implement the plan, as in "Please implement the plan for the pilot", build every phase in order without stopping. For each phase:

1. Build it, with tests.
2. Check every success criterion and fix whatever fails.
3. Review the diff and fix what the review finds.
4. Tick off its criteria in `docs/PLAN.md` and update `docs/STATUS.md`.
5. Commit. The pre-commit hook runs the checks; if it fails, fix the problem and commit again.

When the last phase is done, review the whole product, not just the last diff. Then run `npm run check` and report the results.

## The review

Read the diff as a reviewer of a pull request would, against `docs/CODE_STANDARDS.md`. Look at each changed module in full, and ask:

- Does each piece of code sit in the module whose job it is? Does any module reach into another, or depend on one above it?
- Is anything written twice, such as a URL, a path, a constant, a loaded file or a helper?
- Does the code use the framework's own way of doing this, or a workaround?
- Do the agent's instructions give a goal and rules, or a script?
- Could each new test fail if the thing it checks broke?
- Would this pass review as a pull request?

If any answer is wrong, fix it before you commit. A shortcut taken to make a phase pass is a finding too.

## Rules

- Add tests with each change. Tests never call a model; use a stub model.
- Outside a plan, review and then commit each change once you have checked it.
- Run `npm run check` before you hand work over.
- Never use `git commit --no-verify`.
- Never lower a threshold, turn off a rule or exclude a file to get a green run. If a rule looks wrong, stop and ask.
- Keep `docs/STATUS.md` up to date, including how the code is organized.
- Never push.
- Don't open `data/evals/` unless you're asked to.
- Everything must work on Windows: write `package.json` scripts as `uv run` commands or `.mjs` files.
