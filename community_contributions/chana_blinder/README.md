# Week 1 Day 5 — A cross-model review of the harness

Hanna Blinder

**Coding agent:** Claude Code (Claude Opus 5.5). **Reviewers:** Claude and OpenAI Codex.

**Tech stack:** Python, FastAPI, SQLite, LangChain, React, TypeScript and Playwright.

[My harness implementation](https://github.com/byakushka-cmd/undercover/tree/chana_Blinder/day_5) | [Harness plan](PLAN_HARNESS.md) | [Review guide](HUMAN_REVIEW.md) | [Week 1 Day 3 pilot](PILOT.md)

The harness plan is the one approved and built, with a closing section that lists the four points changed after approval and why; I approved all four. The review guide is what came out of the experiment.

## The experiment

After the harness passed its own plan (100 Python tests, 98% coverage, a live run of five claims), Claude and Codex each audited the same commit for correctness and code quality. Every finding was then treated as a claim to verify: reproduced with a failing test or a script on a throwaway database before anything was fixed.

What the audits found and verification confirmed:

- **Attempt ownership:** a stale worker whose run had been recovered could report, and pay, a decision another worker made.
- **Lost responses:** a lost release, payment, finish or run-open response led to a double write, a wrong report or a run left running for 15 minutes.
- **Setup errors:** a missing API key counted as a claim failure, so two runs moved a healthy claim to "left for a handler".
- **Consistency:** run reads were not one snapshot, a read was recorded and returned in different transactions, and reseed checked and rebuilt in two steps, so a run opened between them was lost.
- **Reporting:** "not reached" listed all 25 waiting claims for a run capped at 2, and a run's history was lost when another run reused the claim.
- **Control flow:** the agent decided whether a run had ended by matching English error text.
- **Tests:** a duplicate-decision check counted rows by a primary key and could never fail, and a concurrency test still passed with the rule it guarded switched off.
- **Evidence:** a customer's history left out their earlier claims in the queue, which the repeat-claim rule counts.

Low-value debt and style points, such as search ranking and a missing CHECK constraint, were left for later. The two reports overlapped only in part, and fault injection during the fixes found three more defects, including one introduced by an earlier fix.

## The remediation

Root causes first, then the smallest fix inside the existing architecture, with no new dependencies:

- refusals carry a stable `code`, and the agent branches on codes and typed outcomes, not strings
- one backend client for the agent, one way to close a run and one outcome type for both CLI modes
- a decision counts only if this thread recorded it; lost responses are recovered by reading the state back before any retry
- a `run_claims` table keeps each run's claims, and every event carries its run ID
- a queue run finishes only when each of its claims is ticked off on its to-do list

Every fix came with a regression test that failed first. Four points of the approved plan changed, and each is recorded in the plan for approval rather than edited silently: the queue call limit (the approved retry rule needs six calls per claim, not four), the finish rule, the budget stop and the fallback summary.

## The self-improvement mechanism

`HUMAN_REVIEW.md` turns each validated finding into a reusable check, with the example that taught it, such as "after a lost response, read the state back before retrying a write that isn't safe to repeat" or "a mutation check must disable every rule that guards the behaviour". `AGENTS.md` makes it required reading for every audit and fix, and the agent updates it after each cycle: new lessons only once verified, rules refined rather than patched with exceptions, duplicates merged, and a dated log line.

## Results

| | Before | After |
|---|---|---|
| Python tests | 100 | 127 |
| Python coverage | 98% | 98% |
| Vitest tests | 21 | 23 |
| Playwright tests | 6 | 6 |

All 25 claims were then worked live on the default model (`deepseek/deepseek-v4.1-flash`) in two runs, with no failures, no retries and nothing left for a handler. Scored afterwards against the handlers' decisions on the development set:

- outcomes (approve, decline, refer): **25/25**
- payouts: **24/25**
- cited wording section among those the handlers referenced: **23/23** (two decisions rest on the claims manual, which the agent can't cite)

The one wrong payout misread an add-on's scope. It was over the sign-off limit, so it waited for a handler before any payment.

## Limitations

- One run on the development set, with one model. Model output varies between runs, and the 25 held-out claims were not scored.
- The agent never saw the evaluation answers, but the instructions were written while working with the same 25 claims.
- These results check outcomes, amounts and citations, not the quality of each written reason.
- Real provider failures and a real Ctrl-C during a tool call were tested only with stubs; nothing was run on Windows; cost was not measured.
- The Codex findings came to me as summaries, not the full report.
