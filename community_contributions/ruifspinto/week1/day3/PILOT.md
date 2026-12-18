# UnderCover Claims Pilot — Rui Pinto

- **Fork**: https://github.com/RuiFSP/undercover/tree/main
- **Plan**: https://github.com/RuiFSP/undercover/blob/main/docs/PLAN.md

## What I built

The Week 1 Day 3 pilot from `docs/SPEC.md`, in six phases: a FastAPI and SQLite backend, a LangChain agent that reaches it only through its API, a React dashboard for the handlers, and an evaluation against the handlers' decisions.

### Backend

- The 25 claims from `data/`, with the four states `waiting`, `in_progress`, `awaiting_signoff` and `decided`.
- The $1,000 approval limit comes from `data/company.json`. The payment route refuses an over-limit payout until a handler signs off, even when the agent calls it directly.
- `release_claim` returns an undecided claim in progress to the queue when an agent run stops early.

### Agent

- LangChain `create_agent` on OpenRouter, GPT-6 Luna at low reasoning effort by default, with the model overridable through `MODEL_NAME`.
- Six tools: `get_claim`, `get_policy_wording`, `start_claim`, `log_step`, `record_decision` and `pay_claim`.
- `uv run -m agent` works every waiting claim in queue order; `uv run -m agent CLM-1001` works one.
- The activity trail is for handlers. The agent does not read earlier steps back, so a retry decides from the claim and the wording alone.

### Dashboard

- The queue with the four states and a separate Decision column: `Approved $x`, `Declined`, `Referred` or `None yet`.
- The claim in full: story, items, documents, policy, customer history, live activity, decision and payment.
- Sign-off for an over-limit payout, and the agent instructions read only.

## Results

| Check | Result |
|---|---|
| Decision accuracy | 20/25 (80.0%) |
| Routine and hard claims | 20/20 (100.0%) |
| Payout accuracy on expected approvals | 12/14 (85.7%) |
| Over-limit approvals held | 3/3 |
| Tests | 49 Python, 7 dashboard and 5 Playwright pass |

The five misses are all `manual` claims. They need the claims manual or a rule from the customer's history, which the pilot deliberately leaves out. The first full run scored 18/25; tightening the instructions to check the section 9 exclusions and require complete documents moved it to 20/25.

## What I learned

1. **The $1,000 rule belongs in the backend.** The model can approve $3,750 and still be stopped at payment. A prompt is not enforcement.
2. **A failed run must not leave a claim stuck.** One claim ended `in_progress` with no decision when the model stopped after reading the claim. The CLI now releases it back to `waiting`, with the reason in its activity.
3. **Do not feed the activity trail back to the agent.** A retry read its own earlier note and anchored on it, approving $74 instead of the handler's $186. The trail stays for handlers; the agent gets the claim without it.
4. **Status and outcome are different questions.** An over-limit approval is `Waiting for sign-off` and `Approved $1,150.00`. Showing both in the queue makes the state and the decision readable at a glance.
5. **The 80% target is really about the routine and hard claims.** The wording-only design gets 100% there; the manual claims are the next build's problem.

## What I would do next

Add the claims manual and the customer-history rules the manual claims need, then the context layer and the held-out evaluation later in the course.

## Known gaps

No sign-in, payments are recorded in SQLite rather than sent, and there are no customer messages. The dashboard does not start the agent; the command line does.
