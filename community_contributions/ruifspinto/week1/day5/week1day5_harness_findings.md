# Week 1 Day 5: the UnderCover Agent's queue harness

> **Short version:** I built the Week 1 Day 5 product harness in UnderCover: one command runs the queue, the planner chooses the order and keeps a to-do list, each claim goes to a fresh subagent that looks up the wording and manual by section, and failures are retried or left for a handler without stopping the run. After reseeding, a capped run on DeepSeek V4.1 Flash worked five claims and left the other twenty waiting. The code passed a human-style review and the full check suite before handover.

## What the brief asked for

The brief in `docs/HARNESS.md` asked for:

- one run that works every waiting claim in an order the agent chooses, with a to-do list handlers can watch and a short summary at the end
- a cap for trials, and a way to work one named claim
- a fresh claim subagent per claim and per retry
- section lookup in the policy wording and claims manual, with the sections read shown on the claim page
- automatic recovery from model and step failures without leaving claims stuck or deciding or paying a claim twice
- two readable instruction sets, a default model of DeepSeek V4.1 Flash with low reasoning effort, and the existing rules in `docs/SPEC.md` kept intact

I built it into the existing FastAPI/SQLite backend, LangChain agent, React dashboard and Playwright checks rather than adding another framework.

## What was built

### Backend

- Document sections are parsed from `data/policy_wording.md` and `data/claims_manual.md`, with list, section and search operations.
- Claims record which sections they read and keep an ordered activity feed.
- Runs store a cap, status, summary and ordered to-do items with `todo`, `in_progress`, `done` and `left_for_handler` states.
- Claims gain an `attempts` counter and a `needs_handler` state. The first failed attempt returns a claim to `waiting`; the second leaves it for a handler.
- The existing payment guard still blocks an over-limit payout until a handler signs off.

### Agent

The agent is split into small modules:

- `api.py` is the single backend API boundary: base URL, endpoint paths and HTTP calls live there.
- `tools.py` holds all queue and claim tools. Separate `QueueContext(run_id)` and `ClaimContext(claim_id)` contexts are supplied through `create_agent(..., context_schema=...)` and read by tools through `ToolRuntime`, so the model does not pass ids the harness already knows.
- `main.py` owns the model and the claim-run entry point.
- `outcomes.py` owns claim settlement and outcome wording.
- `harness.py` owns queue orchestration: cap, planning, retries, missed claims and summary.

The queue planner writes the to-do list. Each planned claim is started and handed to a new `create_agent` with a clean message list and the claim instructions. If a claim fails before a decision, the harness records the failure and retries once with another fresh subagent. If a decision was already recorded before an error, the harness settles payment from that record without asking the model again. Before finishing, it adds any waiting claim the planner missed if the run is still under its cap.

### Instructions

`queue_instructions.md` and `claim_instructions.md` are goal-based. They state the goal, the domain rules that matter and the available tools, and leave the agent to choose its approach. They are written from the policy wording and claims manual, never from handler decisions in `data/evals/`.

### Dashboard

- The queue shows the five claim status counts above the current run's to-do list and summary.
- The claim page shows the sections read, the read steps in the activity feed and the left-for-handler state.
- The instructions page shows both instruction sets read only.
- Requests go through one dashboard API module, and the queue and claim pages share a polling hook.

## Review and refactor

After the first implementation a human review found real problems: backend calls and paths were scattered through the agent, modules mixed several responsibilities, tools were split between `main.py` and a closure in the harness, and the instructions were numbered scripts.

I fixed those issues and changed the standards so they do not repeat:

- one backend API module with the base URL and every call in one place
- one clear job per module, with no private helper imports across modules
- all tools in `tools.py` using per-agent runtime context
- goal-based instructions instead of fixed workflows
- shared backend transaction and record-lookup helpers
- a shared dashboard request and polling layer
- standards and a code-review checklist in `docs/CODE_STANDARDS.md` and `docs/PROCESS.md`

The review is the part I would highlight most: a green test suite checks behavior, but it did not catch the initial structure. Reviewing module boundaries and instruction style is now part of the handover process.

## Results

A five-claim live trial was run after reseeding, on `deepseek/deepseek-v4.1-flash` with low reasoning effort and no `MODEL_NAME` override. The planner chose CLM-1001, CLM-1008, CLM-1011, CLM-1018 and CLM-1010:

| Claim | Outcome |
|---|---|
| CLM-1001 | Approve $420.00, paid |
| CLM-1008 | Approve $2,240.00, awaiting sign-off |
| CLM-1011 | Approve $1,150.00, awaiting sign-off |
| CLM-1018 | Refer |
| CLM-1010 | Decline |

The run finished with `Worked 5 claims: 3 approved, 1 declined, 1 referred, 0 left for handler.` Twenty claims stayed waiting, none was left in progress, and no decision or payment was recorded twice.

`npm run check` passes:

- 73 Python tests with 94.7% coverage
- 13 dashboard tests with 96.6% statement coverage
- 8 Playwright tests

## Caveats and next steps

- The harness has not had a full evaluation rerun. The evaluation recorded in `docs/STATUS.md` is still the pilot's 20/25 on GPT-6 Luna; the next step is `uv run -m agent.evaluate` on the harness model.
- The live trial is capped at five claims, so it proves the flow rather than the queue-wide accuracy.
- There is still no sign-in, real payment or customer messaging. The dashboard does not start the agent; the command line does.
- The held-out claims and security work stay for later builds.

## Reproduce

The work is on your fork's `main` branch: https://github.com/RuiFSP/undercover/tree/main

Read the product docs in [docs/HARNESS.md](https://github.com/RuiFSP/undercover/blob/main/docs/HARNESS.md), [docs/PLAN_HARNESS.md](https://github.com/RuiFSP/undercover/blob/main/docs/PLAN_HARNESS.md) and [docs/STATUS.md](https://github.com/RuiFSP/undercover/blob/main/docs/STATUS.md).

```bash
uv sync
npm install
uv run -m backend.reset
npm run dev
uv run -m agent --cap 5
npm run check
```
