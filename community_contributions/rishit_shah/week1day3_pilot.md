# UnderCover pilot: handler feedback, reruns and retries

By Rishit Shah

The code is in my fork, on [rishit-week1day3-feedback](https://github.com/rishits85/undercover/tree/rishit-week1day3-feedback). It starts from Ed's `week1day3-end` and adds four features, each planned in `docs/` before it was built.

## What I added

**1. Send a claim back to the agent with feedback** (`docs/PLAN_FEEDBACK.md`)

A handler who disagrees with a decision, or knows something the agent didn't, can send the claim back with a note. The agent reads the note as new information, decides the claim again from the start, and says in its reason how the feedback changed the decision, or why it didn't.

**2. A history of decisions and payments** (`docs/PLAN_FEEDBACK.md`)

- Each decision on a claim is kept, with its payment, so a rerun adds to the claim's history instead of replacing it.
- The claim page shows the earlier decisions and feedback, and each run's steps under its own heading.
- When a paid claim is decided again, the agent pays only the top-up: the new payout less what was already paid. If nothing more is owed, nothing more is paid.

**3. Retrying when OpenRouter limits the rate** (`docs/PLAN_RETRY.md`)

- My OpenRouter account was new, and its rate limit made claims fail partway through the queue. The agent now waits and retries on a 429: 30 seconds, then 1, 2, 4 and 8 minutes, about 15 minutes in all. If the response has a `Retry-After` header, it waits that long instead, up to 8 minutes.
- A claim whose run fails is marked Failed, with the error on the claim page. The next `uv run -m agent` picks up from the first failed claim and carries on through the queue.
- On a 402 (out of credit), the batch stops at once and says to top up, since waiting won't help.

**4. Documents first** on the claim page.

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

**A small feature can need a bigger design.** "Send a claim back" sounded like one button. Planning it showed it needed a history of decisions and payments, and a rule for paying on a rerun so a claim is never paid twice. Working that out in `PLAN_FEEDBACK.md`, before any code, was much cheaper than finding it in a test.

**Different errors need different answers.**

- A 429 means slow down, so the agent waits and tries again.
- A 402 means out of credit, and waiting won't fix that, so the batch stops.
- If one claim is still rate-limited after five retries, the batch stops there, because the claims after it would hit the same limit.
- Each retry is a fresh run, with its steps kept on the claim page beside the earlier attempts.

**Retries made a new account usable.** On the first full run with retries, OpenRouter rate-limited two claims, CLM-1012 and CLM-1022. Each waited 30 seconds and was then decided. All 18 claims that had failed before were worked: 7 approved, 6 declined and 5 referred.

**Stub models made the failures cheap to test.** Every failure path is tested without a paid call:

- A stub model raises errors in turn and then answers.
- The 429 and 402 errors are the OpenAI client's own error classes, with real `Retry-After` headers.
- The wait goes through one `sleep` function that the tests replace, so "wait 8 minutes" takes no time at all.

For the live check, asking for a model that doesn't exist gave a real error to check the Failed state with.
