# Week 1 Day 5: the harness, then a cleanup from a code review

Brian Saastad

My build of the harness brief in `docs/HARNESS.md`, on top of my own pilot, followed by a cleanup I planned after a code review of the harness. The code is in my fork:

- The branch: [week1-day5-saastad](https://github.com/saastabp/undercover/tree/week1-day5-saastad)
- The cleanup's plan: [docs/PLAN_CLEANUP.md](https://github.com/saastabp/undercover/blob/week1-day5-saastad/docs/PLAN_CLEANUP.md)
- What's built and how to run it: [docs/STATUS.md](https://github.com/saastabp/undercover/blob/week1-day5-saastad/docs/STATUS.md)

## The harness

Built from `docs/PLAN_HARNESS.md` in five phases, with a commit for each:

- A queue agent that works the whole queue, with `--cap N`. It plans a to-do list, hands each claim to a fresh claim agent through `work_claim`, and is sent back to work, up to three times, if it tries to finish with claims missed.
- A claim agent with eight tools. It lists, reads and searches the sections of the policy wording and the claims manual, rather than being handed the whole wording.
- Failed runs recorded with their reason. The first puts the claim back in the queue, and the second leaves it for a handler.
- On the dashboard: the current run's to-do list and summary, the sections each decision read, and a claim's failed runs.

## The cleanup

After the harness I asked for a code review of structure, not only of bugs: organization, modules and repeated constants. I turned its findings into a seven-phase plan and added two features of my own, filters and pages on the queue:

1. **Bugs.** The queue agent's parallel tool calls let a run capped at one claim work three, so claims are now worked one at a time. A Ctrl-C now records why the run stopped.
2. **The backend's layout.** A router module per area, SQL only in the modules that own the records, and the request ID on every log line. A test checks that each module imports only from the layers below it.
3. **Response models.** Every operation has a Pydantic response model. The OpenAPI schema is committed, with a test that fails while it's out of date.
4. **The agent's layout.** The backend client, the model and the report text each have a module of their own. A contract test checks the agent's copies of the backend's names.
5. **Generated types.** `openapi-typescript` generates the dashboard's API types from the schema, so a renamed field fails `tsc`. The dashboard gets the same layer test.
6. **Filters and pages.** The state counts filter the queue, and a paging bar shows 10, 25 or 50 claims at a time. The bar stays on screen, and the view is kept in the address.
7. **Handover.** The conventions went into `docs/CODE_STANDARDS.md`, and a live run checked the whole product.

## Results

Two live runs of `uv run -m agent --cap 5` on freshly seeded databases gave the same decisions, in about two minutes each: CLM-1001 approved and paid at $420.00, CLM-1008 approved at $2,240.00 and CLM-1011 at $1,150.00, both waiting for sign-off, CLM-1018 referred and CLM-1010 declined. After the cleanup, a live run on CLM-1001 and CLM-1008 gave the same decisions again.

`npm run check` passes: 173 Python tests at 99% coverage, 131 dashboard tests and 22 Playwright tests. No test calls a model.

## Takeaways

- **A review of structure found bugs as well.** The cap broke only when the model asked for several claims at once, which no test had done.
- **Turn conventions into checks.** Generated types and the layer tests fail the build when the code drifts, so the structure survives the next build.
- **Run it for real.** Live runs and a keyboard check found what the tests didn't: "up to 1 claims" on the command line, and Prev and Next dropping keyboard focus at either end of the queue.
