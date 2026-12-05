# Week 1 Day 5: my harness build

My build of the Week 1 Day 5 brief (`docs/HARNESS.md`), on top of my own pilot from Day 3.

- The work: https://github.com/sridathballeda/undercover/tree/week1day5-sridath
- The plan it followed: https://github.com/sridathballeda/undercover/blob/week1day5-sridath/docs/PLAN_HARNESS.md

## What it builds

- **Two agents.** A queue agent plans a run as a to-do list and hands each claim to `work_claim`, a tool that starts a fresh claim agent and returns one line built from the backend's record of the claim. The queue agent never sees a claim's tool calls, only those lines.
- **Runs.** `uv run -m agent` works the whole queue, `--max 5` caps it for a trial, and `uv run -m agent CLM-1001` works one claim. The backend refuses a claim beyond the run's cap.
- **Failures.** A claim that fails goes back in the queue, and on its second failure it is left for a handler. Starting a run puts back any claim an earlier run left in progress.
- **Middleware.** Retries on model and tool calls, a limit of 25 model calls per claim, and `FinishCheck`, an `after_model` check that sends the queue agent back to work if it tries to finish while waiting claims are still within the cap.
- **Documents by section.** The claim agent gets the contents of the policy wording and the claims manual, and looks up what it needs with `search_documents` and `read_section`.
- **Dashboard.** The run's to-do list, progress and summary on the queue page, the sections each claim agent read, failures, and the brand colors filled in.

## Results

On `deepseek/deepseek-v4.1-flash` at low reasoning:

| Run | Claims | Time | Approved | Declined | Referred | Failed |
|---|---|---|---|---|---|---|
| Trial, capped at 5 | 5 | 2m 15s | 3 | 1 | 1 | 0 |
| The rest of the queue | 20 | 8m | 12 | 4 | 4 | 0 |

The three payouts over $1,000 waited for a handler's sign-off, as the rules require. I haven't scored the decisions against `data/evals/` yet.

## Takeaways

- The first live run found two mistakes that no test did: the queue agent marked a referred claim as left for a handler, and its summary miscounted. Both were fixed in the queue instructions, by saying that a referral is a decision and that the summary is counted from the lines `work_claim` returned.
- Building `work_claim`'s line from the backend's record, not from the claim agent's last message, made the summary checkable.
- A check in middleware beats an instruction for the things that must happen. `FinishCheck` asks the backend what's left, so the agent can't stop early by mistake.
- With the documents served by section, each claim agent in the trial read 10 to 12 of the 26 sections, not the whole wording and manual.
- A stub model that raises scripted errors tested retries, failures and the second try without calling a model.
