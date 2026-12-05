# UnderCover pilot: Rodney Reed

My build of the claims pilot from `docs/SPEC.md`, made with Claude Code.

**Code:** https://github.com/mistereed/undercover/tree/week1day3-rodney
**Plan:** [PLAN.md](PLAN.md), six phases with success criteria

## What I built

1. Records and the read API: FastAPI on SQLite, seeded from `data/`
2. Decisions, payments and the sign-off rule, enforced in the backend
3. The UnderCover Agent, with six tools on the API and its steps posted as it works
4. The dashboard's look and the queue, in light and dark modes
5. The claim page with the agent's steps live, a sign-off panel, and the read-only instructions
6. A run of the whole queue on the real model, and the handover

Before planning, I made the docs my own: a new palette and fonts in `BRAND.md`, two more code standards (business names, type hints) and a step in `PROCESS.md` asking for a walkthrough of the build at the end.

## Results

GPT-6 Luna worked all 25 claims in under three minutes: 15 approved, 6 declined and 4 referred. Twelve approvals were paid straight through ($4,763.00). Three were over the $1,000 limit and waited for a handler; I signed one off in the dashboard.

`npm run check` passes: 37 Python tests at 99% coverage, 18 dashboard tests and 5 Playwright tests. I haven't scored the decisions against the handlers' yet.

## Takeaways

- **Put the rule where the money moves.** The $1,000 limit lives in the payment operation, not the prompt. The tests show it refuses an agent's payment over the limit whatever the agent does.
- **The first real run finds what stubs can't.** Every stub test passed, but on its first real claim the agent called `get_customer` with the claim id before it had read the claim, and decided without the customer's history. One line in the instructions fixed it.
- **Keep the tests away from your data.** The end-to-end tests run on their own database and ports, so `npm run check` never changes what I'm looking at in `npm run dev`.
- **Check the check.** `npm run check` failed before I wrote any code: a contribution's own `pyproject.toml` pulled its files into the format check. A one-line exclude in the root config fixed it.
- **Working isn't accurate.** The agent gets through the queue, but only scoring it against the handlers' decisions will show how good it is.

## Run it

```
npm run dev                  # backend and dashboard, at http://localhost:5173
uv run -m backend.seed       # reset the queue
uv run -m agent CLM-1001     # work one claim and watch it on its page
uv run -m agent              # work every waiting claim
```
