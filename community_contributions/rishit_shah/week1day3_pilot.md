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

- **Planning first paid off.** Writing the feedback plan brought up the double-payment problem on reruns before any code was written.
- **Plan for failure from the start.** An earlier run ran out of credit partway through the queue and left 19 claims stuck In progress, with nothing to say why.
- **Waiting out rate limits works.** On the first full run with retries, OpenRouter rate-limited two claims. Each one waited 30 seconds and was then decided, and all 18 failed claims were worked.
- **Stub models made the failures cheap to test.** The tests raise 429s, 402s and Ctrl-C without a single paid call.
