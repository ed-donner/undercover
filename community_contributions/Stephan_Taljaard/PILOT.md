# Stephan Taljaard's UnderCover pilot

This is my Week 1 pilot for Ed Donner's AI FDE course, built from the project
brief with Hermes Agent as my coding agent.

[My pilot build](https://github.com/malmanyeza/undercover/tree/week1day3-stephan-taljaard-pilot)
| [The plan I followed](PLAN.md)

## What I built

- A FastAPI backend over SQLite, seeded from `data/` into 25 claims, 50 policies,
  49 customers, 3 plans and 3 handlers. 18 routes: the reads the agent needs
  (claims, policy, plan, customer history without contact details, policy
  wording, instructions, handlers, steps) plus the writes that move a claim.
- A LangChain agent (`create_agent` over `ChatOpenAI`) that fetches its own
  instructions from the API, then works a claim through tools that each wrap a
  single backend operation: `get_claim`, `get_policy`, `get_customer_history`,
  `get_plan`, `get_policy_wording`, `record_decision`, `pay_claim`. It decides
  from the policy wording alone — no claims manual — works the payout out from
  the plan's limits and deductible, cites the section and explains in two or
  three sentences. `uv run -m agent` works the whole waiting queue in order;
  `uv run -m agent CLM-1001` works one claim.
- A React dashboard in the brand: a queue page with state counts, a claim page
  with the story, items and documents, a decision panel, a live steps panel that
  polls every two seconds while the agent works, a handler sign-off control for
  over-limit approvals, and a read-only instructions page. Hash routing and a
  typed API client, no router library.
- The $1,000 sign-off rule lives in `pay_claim` and `sign_off`, not in the
  prompt. `pay_claim` returns 409 when there is no approval, when the amount
  differs from the approved payout, or when an over-limit payout has no
  sign-off. An approved claim over the limit sits in `waiting_for_signoff` and
  stays unpaid until a handler signs it off.
- Five Playwright scenarios run over a freshly seeded database with the claim
  states set through the API, so the browser tests never call a model.

No sign-in, no real payments, no customer messages. The backend and the seed
never read `data/evals/` or `data/security/`, and a test asserts it.

## Validation

Measured on this machine, today:

- Python: **38 tests passing, 94.94% coverage** (`backend`, `agent`).
- Frontend: **21 tests passing** across 7 files, 91.01% statement / 93.37% line
  coverage.
- End-to-end: **5 Playwright scenarios passing**, including the one where a
  $1,250.00 payment is refused until Dana Whitfield signs off and is paid only
  after.
- `npm run check` passes end to end (ruff, pyright, pytest, prettier, eslint,
  tsc, vitest, playwright).

What the numbers do not prove: no live-model accuracy score. The tests use
scripted stub models, so they verify the workflow and the guard rails, not the
quality of the decisions. A live run of the queue did approve CLM-1001 for
$420.00 against policy sections 3 and 10 with the payment recorded, and that is
one claim, not an evaluation.

## My takeaways

- **Put the rule in the backend, not the prompt.** The interesting failure mode
  is not the agent refusing to pay — it is the agent being persuaded, or just
  wrong, and the system letting it through. Making `pay_claim` return 409 meant
  I could test the guard rail without a model in the loop at all.
- **Separating the decision from the payment paid off immediately.** An approved
  claim can still be unpaid or waiting for sign-off, and modelling those as
  distinct states made the dashboard and the sign-off flow fall out for free
  instead of needing special cases.
- **A plan with checkable success criteria changes how you review an agent's
  work.** With each phase ending in curl commands and test assertions, "done"
  meant something observable, and I could tell implemented behavior from
  assumptions the agent had made.
- **The agent should only see what the API gives it.** The tempting shortcut is
  to let the agent read the data files directly. Keeping every read behind an
  operation is what makes the "no eval data" claim testable rather than a
  promise.
- **Estimates are not measurements.** Every speed and fit number I had before
  running anything was a roofline guess; the tests are the only thing I trust,
  and they say nothing about decision quality.

The full implementation lives on a branch of my fork. This contribution shares
the write-up and a copy of my plan so other students can follow the approach
without changing the course product.
