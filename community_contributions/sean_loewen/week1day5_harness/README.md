# Week 1 Day 5: the harness, to 100% on the queue

My build of `docs/HARNESS.md`, then changes that took the agent to 100% against the handlers' decisions on the 25-claim queue.

Code: https://github.com/thegozarian/undercover/tree/thegozarian/week1day5 (plan in `docs/PLAN_HARNESS.md`, state in `docs/STATUS.md`).

## The harness

- A queue agent works the whole queue or a capped run, writes a to-do list, and hands each claim to a fresh claim agent, five at a time.
- Retries for the model and the backend, a call limit, a claim left for a handler after two failures, and a check that sends the agent back for missed claims.
- The wording and the manual are split into 49 sections the agent reads by id, instead of whole documents.

## Higher accuracy

| | Overall accuracy |
|---|---|
| Harness as planned | 97.7% |
| Plus a detective and two rules | 100%, 100% (a later run 99.5%) |
| Plus the goods register | 100%, 100% |

- **A detective.** Before each claim, one model call briefed as Sherlock Holmes reads every section and the claim, and replies with section ids only. With reasoning off it takes under a second and about 30 tokens, against 20 to 70 seconds with reasoning, for much the same picks.
- **Two rules.** A required document must itself show what the wording asks; the customer's account never stands in for it. Definitions and lists in the wording apply strictly.
- **A goods register** (`data/goods_types.json`). Every item of goods carries a type id, such as `G-HEADPHONES`, and the wording marks the goods it names with the same ids, as in "phones [G-PHONE]". The agent matches ids, never names, so "phones" can no longer cover headphones.

A full run of 25 claims takes 2 to 4 minutes and costs about €0.07.

## The dashboard

- Run the queue with a cap, and Reset the data, both with safeguards against double clicks and runs in progress.
- Per claim: measured time, tokens in and out, the billed cost in euros (ECB daily rate), and whether the decision and payout match the handler's.
- An overall accuracy score: the average of decision accuracy and how close the total payout is to the handlers'.
- The detective's choice and the sections read, each item's goods type, a sticky table header and a collapsible run summary.

## No answer key leakage

The backend reads `data/evals/decisions.json` only to score claims already decided, through operations no agent can call. A test records every request, response and prompt in a run and fails if any answer key field or handler's wording appears; planted leaks confirm it catches them.

One caveat: the rules and the register were tuned on this queue, so the held-out claims are the fair test.
