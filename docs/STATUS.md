# Status

The pilot is built, from `docs/PLAN.md`, and so is the agent's harness, from `docs/PLAN_HARNESS.md` (the brief is `docs/HARNESS.md`), with every check passing.

## What's built

- `backend/`: FastAPI on SQLite in WAL mode. The database is `backend/undercover.db`, or the file in `UNDERCOVER_DB`. On startup the backend creates its tables, seeds them from `data/` if the database is empty, returns any claim left in progress to the queue (without counting a failure) and marks any run left going as failed. It never loads `data/security/` or `data/knowledge.json`, and reads the handlers' decisions in `data/evals/decisions.json` only to score claims that already have a decision, for the dashboard's results; no agent tool reaches them.
  - Records: `list_claims`, `get_claim` (with its failures and the sections read), `get_policy` (with the plan's limits, deductible and add-ons), `get_customer`, `get_claim_history`, `get_policy_wording`, `list_handlers` and `health`
  - Goods types: `data/goods_types.json` gives each type of goods an id (`G-PHONE`, `G-HEADPHONES` and so on, in families such as `F-DEVICES`). The seed gives each item of goods its ids, as entered with the claim; the sections mark the goods they name with the same ids in brackets, such as "phones [G-PHONE]"; `list_goods_types` serves the table, which both the detective and the claim agent get in their system prompts, and the claim agent decides what an item is from its ids alone. The claim page shows each item's goods type
  - The documents: `backend/documents.py` splits the policy wording and the claims manual into 49 sections and notes with ids from their own numbering (`W5` is wording section 5, `M7.4` the manual's note on wild animals). `get_claim_file` returns everything the agent needs to start on a claim: the claim, the policy, the history, two worked-out facts (days from incident to filing, and the earlier claims filed in the 12 months before) and the contents with the sections the claim likely needs marked as suggested. `read_sections` returns sections by id and records each read on the claim
  - Workflow: `run_agent`, `start_claim`, `fail_claim`, `record_step`, `list_steps`, `record_decision`, `pay_claim`, `sign_off` and `get_instructions`
  - Results: `record_usage` records each claim agent attempt's measured start and end time, model calls, tokens in and out, and the cost OpenRouter billed in US dollars, converted to euros at the ECB's daily reference rate (fetched once a day; the rate is stored with the cost, and a cost stays in dollars if the ECB can't be reached). `list_results` adds up each claim's attempts and scores decided claims against the handlers: the decision must match and the payout be within $1.00. `get_accuracy` scores the claims the agent decided in its runs (those with a recorded attempt) together: decision accuracy is the share of decisions that match; payout accuracy is how close the agent's total payout is to the handlers', `max(0, 1 - |handlers' total - agent's total| / the smaller total)`, so 100% when they match and 0% at double or half; overall accuracy is the average of the two
  - Runs: `run_queue` (starts the queue agent in the background), `start_run`, `get_latest_run`, `update_todos` and `finish_run`. One run at a time
  - `reset_data` resets the database to the seed data, as `uv run -m backend.seed` does, and is refused while a run is going or a claim is in progress
  - Claim states: `waiting`, `in_progress`, `awaiting_signoff`, `decided` and `needs_handler` (left for a handler). An approve over $1,000.00 is held at `awaiting_signoff`, and `pay_claim` refuses it until a handler signs off; the sign-off releases the payment. `fail_claim` sends a claim back to `waiting` after its first failure and to `needs_handler` after its second. A claim is started, decided and paid at most once, even when two requests arrive at the same moment
  - The agent's instructions are in `backend/instructions/queue.md` (running the queue) and `backend/instructions/claim.md` (working a claim), written from the policy wording and the claims manual
- `agent/`: the UnderCover Agent, two agents on LangChain's `create_agent` and OpenRouter
  - The queue agent (`agent/queue_agent.py`, `run_queue(cap)`): lists the waiting claims, chooses the order, writes a to-do list, hands claims to `work_claims` and writes a summary for the handlers. Its harness: `work_claims` refuses claims past the cap, runs up to five claim agents at once and ticks the to-do list itself; a claim agent's failure never stops the run; the missed-claims check (our own middleware) sends the agent back, at most twice, when it tries to finish with claims it should still work; model retry and a 50-call limit
  - The claim agent (`agent/claim_agent.py`, `run_claim(claim_id, thread_id)`): starts fresh on one claim. First the detective (`agent/detective.py`), one model call without reasoning and briefed as Sherlock Holmes in `backend/instructions/detective.md`, reads every section of the wording and the manual (`list_sections`) and the claim file, and replies with the ids of the sections that could stop or settle the claim; they are recorded on the claim as a Detective step and as reads (if it names none, the file's suggested sections are used). The claim agent then starts with those sections in full and a list of the rest, reads more if the facts call for it, records the decision and pays, with three tools bound to the claim (`read_sections`, `record_decision`, `pay_claim`). Tool calls run in the order asked. Its harness: model retry, tool retry on network and server errors, a 12-call limit, and `fail_claim` on any failure. It reports one line, built from the backend's record, with its model calls and tokens, which are also recorded as the claim's last step
  - The model is `deepseek/deepseek-v4.1-flash`, with low reasoning effort for the queue agent and the claim agent and reasoning off for the detective, or the model in `MODEL_NAME`
- `dashboard/`: React, Vite and TypeScript in the UnderCover brand, with light and dark modes
  - Queue (`#/`): a Reset the data button, which asks to confirm before it clears every decision, payment, run and step; a count of claims in each of the five states, with the overall accuracy beside them; the Agent run panel with a Run the queue button and a cap field, the latest run's state, its to-do list (To do, In progress, Done, Left for a handler) and its summary, hidden until opened; a table of the claims with the summary, amount claimed, state, decision and payout, and the agent's time, tokens in and out, and cost in euros on each claim, and whether its decision and payout match the handler's. Refreshed every few seconds
  - Claim (`#/claims/CLM-1001`): the claim in full, its policy and the customer's earlier claims; the decision with its payout, calculation, reason, policy section and payment status; how often the agent has failed on it; a Run agent button on a waiting claim; what the agent read on its latest run; the agent's steps on its latest run, refreshed every second; and, for a payout over $1,000.00, a sign-off where a handler picks their name
  - Agent instructions (`#/instructions`): the instructions for running the queue, choosing the sections and working a claim, read only
- `e2e/`: Playwright tests of the queue, a decline, the sign-off of a held payout, the instructions, a run's to-do list, a claim left for a handler and the sections read. They run their own backend (port 8100) and dashboard (port 5180) on a fresh database in the system's temp folder, so they never touch the development data

## The live trial

After reseeding, `uv run -m agent --cap 5` on DeepSeek V4.1 Flash worked five claims in 37 seconds and left the other twenty waiting: CLM-1001 approved and paid $420.00, CLM-1008 and CLM-1011 approved and held for sign-off ($2,240.00 and $1,150.00), CLM-1018 referred for proof of value, and CLM-1010 declined. Each claim agent read only its suggested sections.

| | Plan's estimate | Trial |
|---|---|---|
| Model calls per claim | 4 | 3.2 (3 on four claims, 4 on one) |
| Tokens per claim (input and output) | about 15,000 | 15,766 |
| Queue agent for the run | a few thousand tokens | 6 model calls, 15,580 tokens |
| Five claims, end to end | about 9 model calls in a row | 37 seconds |

The claim agent takes 3 calls rather than 4 because it asks for the decision and the payment in one turn.

## Full runs with the detective

Two full runs of all 25 claims, each after a reset, with the fast detective and the claim instructions that ask for strict reading of documents, definitions and lists:

| | Before the detective | Detective with reasoning | Detective without reasoning, run 1 | Run 2 |
|---|---|---|---|---|
| Decisions matching the handlers | 24 of 25 | 25 of 25 | 25 of 25 | 25 of 25 |
| Payout total against the handlers' $11,799.00 | $11,870.00 | $11,928.00 | $11,799.00 | $11,799.00 |
| Overall accuracy | 97.7% | 99.5% | 100.0% | 100.0% |
| Run time | | 7.4 minutes | 3.7 minutes | 3.3 minutes |
| Claim agents' cost | | €0.18 | €0.076 | €0.064 |

A later run with the same setup paid CLM-1021's headphones at the Electronics Plus limit, reading "phones" as covering them. With the goods register (`data/goods_types.json`), each item carries goods type ids and the wording marks its goods with the same ids, so the agent matches by id. Two more full runs after a reset each scored 100%: 25 of 25 decisions, payouts $11,799.00 against $11,799.00, in 133 and 223 seconds, for €0.078 and €0.071.

## How to run it

- `npm run dev` starts the backend on port 8000 and the dashboard on http://localhost:5173
- In the dashboard, press Run the queue on the queue page, with the number of claims to work (every waiting claim if left empty). Or open a waiting claim and press Run agent to work that one claim
- Or, with the backend running, from the command line:
  - `uv run -m agent --cap 5` works at most five claims, printing each claim's outcome as it finishes with its time, tokens and cost, then the summary and the totals
  - `uv run -m agent` works every waiting claim
  - `uv run -m agent CLM-1001` works one claim
- For a live trial, reseed first and cap the run at five claims
- Reset the data on the queue page, or `uv run -m backend.seed`, resets the database to the seed data
- `npm run check` runs every check
