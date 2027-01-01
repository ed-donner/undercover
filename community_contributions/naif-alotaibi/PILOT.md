# UnderCover claims pilot

Naif Alotaibi, Week 1 Day 3. Branch: `week1day3-naif`

## 1. Project overview

UnderCover Travel Insurance is the fictional insurer in this course. Its three claims handlers work through a queue of claims by hand. My pilot gives them a dashboard and an AI agent that reads a claim, checks it against the policy wording, then approves, declines or refers it with a short explanation. All customer data is fictional and all payments are simulated.

## 2. What I built

- **Dashboard:** React and TypeScript, showing the claims queue, each claim's evidence and policy, the agent's steps and its decision.
- **Backend:** FastAPI, which holds the business rules and is the agent's only route to the claims.
- **Database:** SQLite, loaded with the 25 course claims.
- **AI agent:** built with LangChain. It works one claim or the whole waiting queue from the command line.
- **Model access:** OpenRouter, with the model set by an environment variable.
- **Human in the loop:** a payout over $1,000 can't be paid until an authorized handler signs off. The backend enforces this, even if the agent tries to pay.
- **Automated tests:** pytest, Vitest and Playwright. They use scripted model replies and never call a live model.
- **Browser automation:** the Playwright MCP server, which let the coding agent open and check the running dashboard.

## 3. Development approach

I worked from the written specification and a plan in five phases, each with success criteria. I used two coding agents:

1. **Codex** implemented the pilot, with a commit for each phase.
2. **Claude Code** then tested the finished application in a real browser, reported defects, fixed the ones I approved and added regression tests.

I set the scope and constraints for each step, and approved the live agent run before it started.

## 4. Testing results

| Check | Result |
|---|---|
| Python tests | 19 passed |
| TypeScript tests | 10 passed |
| Playwright end-to-end tests | 4 passed |
| Python coverage | 98.76% |
| TypeScript statement coverage | 96.58% |

The project requires at least 80% coverage. These tests check how the software behaves, not how accurate the model's decisions are.

## 5. Live AI agent experiment

I ran the agent on one claim, using a separate copy of the database and OpenRouter's free model router, `openrouter/free`.

| Item | Result |
|---|---|
| Claim | CLM-1001, a canceled flight home from Rome |
| Model selected | `nvidia/nemotron-3.5-lightning:free` |
| Decision | Approved for $420.00, citing section 3, Trip Delay |
| Execution time | 21.9 seconds |
| API requests | 2 |
| Tokens | 8,551 |
| Inference cost reported by OpenRouter | $0 |

The decision was checked against the policy wording. The delay was 19.25 hours against a 6-hour waiting period, the receipts matched the amount claimed, the total was under the $800 limit, and no deductible applied. This is a single, simple claim, so it shows that the workflow runs end to end, not how accurate the agent is.

## 6. My key takeaways

- **Specification-driven development matters.** A clear spec and testable success criteria gave the coding agents a target and gave me something to review against.
- **MCP lets AI agents work with a browser.** Through the Playwright MCP server, the coding agent could click through the dashboard, measure the layout and take screenshots. It found defects that the existing tests had missed.
- **The backend must enforce business rules.** A model's output can vary, so the payment limit can't depend on a prompt.
- **Human oversight and automated testing work together.** Tests catch regressions, while people stay accountable for scope, approvals and high-value payments.
- **Different coding agents can complement each other.** Having a second agent test the first one's work gave me a fresh check on it.

## 7. Challenges and solutions

| Challenge | Solution |
|---|---|
| On a phone-sized screen, 18 of 68 claim item amounts split across two lines. | A small CSS fix, with a regression test that checks all 68 amounts. |
| The favicon was missing, which caused a 404 error in the browser console. | A new SVG favicon in the brand colors, with a test that it loads. |
| 17 Python tests failed on Windows with "Access is denied". Pytest makes its folders private to the account that creates them, and the evidence pointed to an earlier run under a coding agent's sandbox account. | Pytest now keeps its files in a project folder with normal permissions, and each run gets its own temporary folder. |

## 8. Limitations and future improvements

- **Model accuracy:** only one claim has been run live. Next, I would compare the agent's decisions with the handlers' decisions across many claims.
- **Failure recovery:** if a model request fails partway through, the claim can stay "In progress", and the pilot has no way to reset it. It needs a request timeout, a visible error and a retry.
- **Data privacy:** the agent sends the full claim record to the model provider, including customer contact details. Real use would need data minimization and an approved provider.
- **Scalability:** the agent works claims one at a time, and the data is in a single SQLite file. A larger workload would need parallel processing and a production database.
- **Access control:** the pilot has no sign-in, as the specification allows, so real use would need one.

## 9. Repository link

https://github.com/engnaifabdullah94-coder/undercover/tree/week1day3-naif
