# ResumeScreener: the Week 1 Day 3 pilot on resume screening

I built the Day 3 pilot for my own use case: screening job applications instead of insurance claims. The build is in my fork: https://github.com/shark79/undercover/tree/week1day3-shashankj/community_contributions/shashank-jams

## The mapping

| UnderCover | ResumeScreener |
|---|---|
| claims queue | 25 applications for a Forward Deployed AI Engineer role |
| policy wording | the job description, with an id on every requirement |
| claims manual | a screening rubric: 4 knock-outs, 8 weighted criteria, hold reasons |
| approve, decline, refer | approve, reject, hold |
| payouts over $1,000 wait for a handler | rejections wait for a recruiter, except a work-authorization knock-out |

## What I did

- **Data first.** Synthetic applications with an answer key, a held-out set of 25 that mirrors the queue's label mix, security cases with hidden instructions, fairness pairs and fake personal details for a later masking step. A check script recounts every knock-out from the dates and fails on any label the rubric doesn't support.
- **The same harness.** A folder with UnderCover's layout and every check in place (ruff, pyright, ESLint, strict TypeScript, pytest and vitest at 80%, Playwright, the pre-commit hook), then "plan the pilot" and "implement the plan" in a fresh Claude Code session.
- **Rules in the backend.** The backend computes the score, checks the work-authorization knock-out against the screening answers, and refuses to release a rejection that hasn't been signed off, even when the agent tries.
- **An evaluation script** that scores the agent's screens against the answer key on decision, knock-outs, the two critical ratings and the score band.

## Results

On the 25 queue applications with `openai/gpt-6-luna` at low effort: decisions 24 of 25, knock-outs 22 of 25, critical ratings 11 of 11, score bands 10 of 10, all four checks right on 22 of 25. The misses are an inflated title, an unreadable resume and a role dated by years only. The free model stalled partway through both runs I tried.

## Takeaways

- The answer key needs testing as much as the code. My check script caught four labels that contradicted my own rubric before any model saw them.
- Keep the data's design notes away from the coding agent. My first draft listed every case's intended decision in a document the agent was told to read.
- Deterministic rules belong in code. The backend, not the prompt, works out the score, the work-authorization knock-out and whether a rejection can be released.
- A rubric written for people needs exact rules for a machine: how to count part-time months, what "nothing new" means for a reapplication, which answer wins when two disagree.
