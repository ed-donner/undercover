# Week 1 Day 3: my build of the claims pilot

My version of the UnderCover claims pilot, planned and built with Claude Code from the documents in `docs/`.

Code: https://github.com/shahul-hub/undercover/tree/week1day3-shahul

## What it does

- A FastAPI and SQLite backend that holds the claims queue and enforces the rules
- An agent on LangChain's `create_agent` that reads each claim, policy and history, then approves, declines or refers it through the API
- A React dashboard with the queue, each claim in full, the agent's steps as they arrive, sign-off and the agent's instructions
- Unit tests with a stub model, and Playwright tests on their own database

The plan, with its success criteria, is in `docs/PLAN.md` on the branch.

## Design choices

- The $1,000 limit is enforced in the backend's payment operation, so it does not depend on the agent following its instructions
- The backend loads only named files from `data/`, so the answer key never reaches the database
- Each of the agent's tools is bound to one claim
- The agent gets claim history, not contact details, date of birth or address
- A run that ends without a decision puts the claim back in the queue

## How far it got

- `npm run check` passes: 38 Python tests, 8 dashboard tests and 3 end-to-end tests
- On `openrouter/free`, the agent decided 10 of the 25 claims before reaching the free daily limit: 9 approvals and 1 decline. Two approvals were over $1,000 and waited for sign-off
- Not yet done: the full queue, a referral from a real model, a run on the default model and a comparison with the handlers' decisions

## What I noticed

- 5 of the 10 reasons ran past the three sentences asked for. I tightened the instructions but have not rerun them
- Because failed claims go back to the queue, hitting the rate limit left none stuck in progress
- Vite refused to start a second dev server for the end-to-end tests while `npm run dev` was open, which `--bypass-lock` solved
