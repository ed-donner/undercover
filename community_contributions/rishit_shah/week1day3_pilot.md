# UnderCover pilot: handler feedback, reruns and retries

By Rishit Shah

The code is in my fork, on [rishit-week1day3-feedback](https://github.com/rishits85/undercover/tree/rishit-week1day3-feedback). It starts from Ed's `week1day3-end` and adds three things, each planned in `docs/` before it was built.

## What I added

**1. Send a claim back to the agent with feedback** (`docs/PLAN_FEEDBACK.md`)

- A handler can send a decided claim back to the agent with a note, such as a document the agent missed. The agent then decides the claim again from the start.
- The claim keeps its earlier decisions, payments and feedback, and the claim page shows them with each run's steps.
- If an earlier decision was already paid, a rerun pays only the top-up, so a claim is never paid twice.

**2. Failed claims and retries** (`docs/PLAN_RETRY.md`)

- A run that errors, or that finishes without a decision, now marks the claim Failed with the error. Before, the claim stayed In progress for good.
- `uv run -m agent` works Failed and Waiting claims in queue order, so it picks up from the first claim that failed.
- On a 429 from OpenRouter, it waits 30 seconds, then 1, 2, 4 and 8 minutes, or as long as the `Retry-After` header asks. On a 402 (out of credit), it stops the batch at once and says to top up.

**3. Documents first** on the claim page.

## Try it

```
git remote add rishit https://github.com/rishits85/undercover.git
git fetch rishit
git checkout -b rishit-pilot rishit/rishit-week1day3-feedback
uv sync && npm install
npm run dev
uv run -m agent
```

## Takeaways

**Planning first paid off.** "Let a handler send a claim back" sounds like one button. Writing `PLAN_FEEDBACK.md` showed it wasn't:

- A claim had only one decision and one payment. A rerun would have overwritten the decision, and the agent would have either been refused payment or paid the claim in full a second time.
- So decisions and payments are now kept per decision rather than per claim, and the claim page shows the whole history.
- A rerun pays only the top-up: the new payout less what was already paid. If the new decision pays less, nothing more is paid, and the agent is told why.

Settling that in the plan, before any code, was much cheaper than finding it in a test.

**Plan for failure from the start.** I came back to a queue with 19 claims stuck In progress, all after CLM-1005, with no steps and no error.

- An earlier run had most likely run out of OpenRouter credit. The runner printed "failed" and moved on, but recorded nothing.
- The next run only looked at Waiting claims, and the backend refused to start a claim that wasn't Waiting. So those claims could never be worked again.
- The fix was a Failed state that stores the error, and an operation that the runner calls, never the model. The runner records the failure, and the next `uv run -m agent` picks the claim up again.

The lesson for an agent in a batch is to decide up front what happens when a run fails halfway, because it will.

**Different errors need different answers.** A 429 means "slow down", so the agent waits and retries, backing off from 30 seconds to 8 minutes, about 15 minutes in all. A 402 means "out of credit", and waiting won't fix that, so the batch stops at once and says to top up.

- If one claim is still rate-limited after five retries, the batch stops there, because the claims after it would hit the same limit.
- Each retry is a fresh run with a new thread id, since the agent's memory of a run is in memory only.

On the first real run, OpenRouter rate-limited CLM-1012 and CLM-1022. Each waited 30 seconds and was then decided, and all 18 stuck claims were worked: 7 approved, 6 declined and 5 referred. Without the retries, two more claims would have been left Failed.

**Stub models made the failures cheap to test.** Every failure path is tested without a paid call:

- A stub model raises errors in turn and then answers.
- The 429 and 402 errors are the OpenAI client's own error classes, with real `Retry-After` headers.
- The wait goes through one `sleep` function that the tests replace, so "wait 8 minutes" takes no time at all.

The live check needed a trick: the agent loads `.env` over the environment, so I couldn't fake a bad key. Asking for a model that doesn't exist gave a real 400 to check the Failed state with.
