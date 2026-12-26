# Process

`dotnet restore` and `npm install` at the repo root install everything, including a git pre-commit hook. `npm run dev` starts the .NET backend and the dashboard.

`npm run check` runs every check:

- .NET: `dotnet format --verify-no-changes`, `dotnet build --no-restore -warnaserror`, and `dotnet test` (xUnit) with 80% code coverage
- TypeScript: ESLint, Prettier, tsc, and vitest with 80% coverage
- Playwright end-to-end tests

The pre-commit hook runs the format, build, type and unit test checks on every commit.

## Planning

When asked to plan, as in "Please plan the pilot", write the plan to `docs/PLAN.md` and write no code.

- Split the work into phases, usually 5 or 6, each building on the last.
- Say how the code is organized: the files and classes each phase adds or changes, what each is responsible for, and what it reuses. Check this against the Structure and Agents rules in `docs/CODE_STANDARDS.md`.
- Give each phase detailed success criteria that you can verify yourself: tests that pass, commands and their output, API calls and their responses, and pages you check in the browser with the Playwright MCP server. Write each one as a checkbox.
- Then stop and wait until you are asked to implement the plan.

## Implementing

When asked to implement the plan, as in "Please implement the plan for the pilot", build every phase in order without stopping. For each phase:

1. Build it, with tests.
2. Check every success criterion and fix whatever fails.
3. Review the diff as described below and fix what you find.
4. Tick off its criteria in `docs/PLAN.md` and update `docs/STATUS.md`.
5. Commit. The pre-commit hook runs the checks; if it fails, fix the problem and commit again.

When the last phase is done, run `npm run check` and report the results.

## Reviewing

Passing checks show that the code works, not that it is fit to merge. Before every commit, read the whole diff as a strict reviewer who did not write it, and also the files it touches, because a class often goes wrong a little at a time. Ask:

- Can I say what each class or component does in one sentence, without "and"?
- Is anything written twice: a URL, a record, a status, a conversion?
- Does every call handle failure in the same way, and is any failure ignored?
- Does domain code sit in the harness, or a tool outside `agent/Tools/`?
- Do the agent's instructions give a goal, or have they become a script?
- Would I approve this as a pull request?

A "no" is fixed before the commit, not noted for later. When a review finds a kind of problem that the checks missed, add a rule to `docs/CODE_STANDARDS.md` and, where possible, a check in `agent.Tests/ArchitectureTests.cs` or `dashboard/eslint.config.js`.

## Rules

- Add tests with each change. Tests never call a live model; use a stub `IChatClient` / mock model.
- Outside a plan, commit each change once you have checked it.
- Run `npm run check` before you hand work over.
- Never use `git commit --no-verify`.
- Never lower a threshold, turn off a rule or exclude a file to get a green run. If a rule looks wrong, stop and ask.
- Keep `docs/STATUS.md` up to date.
- After changing the agent's instructions or tools, run a live trial capped at five claims and compare it with the handlers' decisions. Use a separate database through `ConnectionStrings__DefaultConnection`, or ask before reseeding.
- Never push.
- Don't open `data/evals/` unless you're asked to.
- Everything must work on Windows: write `package.json` scripts as `dotnet` commands or `.mjs` files.
