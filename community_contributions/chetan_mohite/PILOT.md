# Week 1 Day 3: the pilot, built for a new customer

Chetan Mohite

Instead of building the pilot for UnderCover, I built the same kind of product for a customer of my own design, to practise the FDE part of the job: starting from a business problem and a blank folder. It was built with Claude Code, from my own spec, data and plan.

**Herdwatch** decides livestock compensation claims for a fictional state wildlife agency. When wolves, bears or mountain lions kill a rancher's animals, the state pays their market value. Two claims officers work the queue by hand today; the Herdwatch Agent works it for them.

Code: [github.com/ChetanM-collab/herdwatch](https://github.com/ChetanM-collab/herdwatch). The plan I built the pilot from is next to this file as `PLAN.md`.

## Starting from zero

I went in small steps, each checked and committed before the next:

1. **The idea.** I looked for the shape UnderCover has: a queue of cases, a short rulebook plus a longer internal manual, a decision with an amount, a human sign-off over a limit, and an answer key the agent never sees.
2. **The spec,** in the customer's voice, then a review of it before any data existed. The review moved the probable-kill rate into the rules and the yearly cap into the manual.
3. **The data.** Program rules and a price table, 15 ranches with traps planted in them (a guard-dog measure that started mid-season, a ranch near its yearly cap, a third claim in a year), the officers' handbook, 25 queue claims, 25 held-out claims and one prompt-injection claim.
4. **A checker,** `scripts/check_data.py`, that works out every decision from the rules and must agree with all 51 answers. It caught a bug in itself on the first run.
5. **The working documents,** `TECH_STACK.md`, `CODE_STANDARDS.md`, `PROCESS.md` and `AGENTS.md`, then a hello-world backend, agent and dashboard.
6. **"Please plan the pilot",** a review of the plan, then "Please implement the plan for the pilot": seven phases, each with its success criteria ticked and its own commit.

## What it does

- **Backend:** FastAPI and SQLite. Claims move from waiting to in progress to decided, or wait for a supervisor's sign-off when a payment is over $2,000. The backend refuses that payment (403) until a supervisor signs off.
- **Agent:** LangChain's `create_agent` on GPT-6 Luna, with four tools: `get_case_file`, `get_price_table`, `record_decision` and `pay_claim`. Every tool call, result and message is recorded as a step. `uv run -m agent` works the whole queue.
- **Dashboard:** React, with the queue and its counts, each claim with its ranch, the agent's steps appearing live, the decision, and a sign-off form. Styled in Swiss Modernism, with every colour checked for WCAG AA contrast in light and dark mode.
- **Checks:** 60 Python tests, 16 dashboard tests and 4 Playwright tests, run by a pre-commit hook.

## Screenshots

The queue after a run of all 25 claims, with three payments still waiting for sign-off:

![The claims queue](screenshots/queue.png)

A claim held for sign-off: the agent's decision and reasons, the sign-off form, the agent's steps, and the ranch:

![A claim waiting for sign-off](screenshots/claim-sign-off.png)

The queue in dark mode, and a declined claim at phone width:

![The queue in dark mode](screenshots/queue-dark.png)

<img src="screenshots/claim-phone.png" alt="A declined claim at phone width" width="300">

## How it differs from UnderCover

| | UnderCover | Herdwatch |
|---|---|---|
| Decisions | Approve, decline, refer | Pay, partly pay, decline, refer |
| Amounts | Plan limits and deductibles | Market value by weight and season, halved for a probable kill, halved again with no prevention measure |
| Hard cases | Policy wording | Conflicting evidence: the investigator and the vet disagree, and the claim must be referred |
| Personal data | Sent to the model | Never sent to the model (below) |

## Keeping personal data away from the model

I added a rule to the spec: no owner's name, ranch name, email or phone may reach the AI model. The agent reads a claim only through a case file the backend builds for it, with every text cleaned of names and anything shaped like an email or phone number. Its tools are bound to the claim being worked, so the model never chooses a claim id. Tests plant names in a report and check that no message the model receives contains them.

An automated security review flagged four gaps along the way, and each fix has a test: the cleaning only covered chosen fields, the model could choose the claim id, a malformed step could break the dashboard, and the decision and payment replies passed the uncleaned claim back to the model.

## A run of the queue

GPT-6 Luna, all 25 claims, about a minute each: pay 11, partly pay 7, decline 5, refer 2. Four payments over $2,000 were held for sign-off.

Scored with `scripts/score.py` against the officers' decisions: **22 of 25** right on both the decision and the amount.

| Difficulty | Score |
|---|---|
| Routine | 13 / 13 |
| Hard | 9 / 9 |
| Needs the handbook | 0 / 3 |

The three misses need the officers' handbook, which the pilot leaves out: a third claim in a year, the yearly cap, and a probable wolf kill in a county with no wolf sightings. In each, the agent gave exactly the answer the program rules alone give.

## After the plan

`PLAN.md` is the plan as approved and built. These came afterwards, so the plan doesn't show them:

- **The agent's tools are bound to the claim it is working.** The plan's tools took a claim id from the model; now the model never supplies one, so text in a claim can't steer it to another claim or to a route that holds personal data.
- **Deciding and paying return only the outcome.** The plan says each tool returns the backend's JSON. For `record_decision` and `pay_claim` that JSON was the whole claim, with its free text uncleaned, so the model now gets only the status, decision and payment.
- **Tool steps must be named JSON.** The backend refuses a tool call or result that isn't, and the dashboard shows any step it can't read as plain text instead of breaking.
- **Scoring and the brand.** The plan left both for later. `scripts/score.py` scored the run above, and the dashboard was restyled to a Swiss Modernism `BRAND.md` written after the build.

## What I learned

- Review the spec before writing any data. Changing a rule after 51 cases exist is expensive.
- Write the answer-key checker with the first cases. It made every later data change safe.
- Plant the hard parts in the records first, then write cases that spring them.
- On Windows, stopping a dev server's task can leave its worker running on the port, serving old code. Check the port, not the task.
- npm 11 enforces `allowScripts`, and a denied package also loses its command, which broke `lefthook install`.
