# Week 1 Day 3: what effort changes in a plan

I planned the pilot twice with Claude Code on Opus 5.5. The first time I forgot to set the effort, so it ran at low. Then I set it to extra high, as Ed does in the lecture, ran "Please plan the pilot" again, and asked Claude to capture the differences between the two plans.

## How to set it

In Claude Code, before "Please plan the pilot":

```
/model opus
/effort
```

Pick **xhigh** (extra high). Both settings are saved as defaults for new sessions.

## What stayed the same

Both plans had the same six phases in the same order: data and read-only API, workflow and the payment rule, the agent, the queue and instructions pages, the claim page, then end-to-end tests and handover. Both kept the $1,000 rule in the backend rather than in the agent's instructions. On a quick read, the low-effort plan looked complete.

## What changed

| | Low effort | Extra high effort |
|---|---|---|
| **An approved claim the agent forgets to pay** | Stays "in progress" until paid, so it gets stuck, and resetting it wipes the decision | The decision sets the status; payment is tracked on its own as paid, not paid yet, or waiting for sign-off |
| **The backend refuses a payment over $1,000** | The tool raises an error | The tool hands the refusal back to the agent. Claude tested it: in LangChain 1.4.2 an error raised in a tool ends the whole run, so the first plan would have crashed the agent instead of showing the block |
| **The model call fails partway (a rate limit, say)** | Not covered: the claim stays "in progress" and `uv run -m agent` skips it from then on | The claim goes back to "waiting" with a step saying why |
| **The test that keeps the answer key out** | Opens `data/evals/`, against the rule in `docs/PROCESS.md` | Checks the queue against `data/claims.json` without opening `data/evals/` |
| **The $1,000 limit** | Not specified | Read from `data/company.json`, the business's own setting |
| **First run on a fresh clone** | Needs a manual reset first | The backend creates its database on first start |
| **The agent's instructions** | A one-line outline | Follow the policy wording's payout steps (section 10) and its exclusions, after Claude read the full wording |
| **Real model run** | One claim | The whole queue, so the dashboard is checked against real decisions, including a claim waiting for sign-off (well under a cent with Luna) |
| **Scope** | Implied | A "Not in this plan" section |

## Lessons learnt

1. **Effort changes how much the agent checks, not what it knows.** At low effort Claude wrote a sensible plan quickly and trusted its assumptions. At extra high it tested them: it ran small experiments against the installed libraries, read the full policy wording and the course guide, and looked at the lint rules the code has to pass. The first four changes in the table came from those checks.
2. **A plausible plan can still be wrong.** I reviewed the low-effort plan and missed all four flaws. They only show up if you know how LangChain handles tool errors, or think through what happens when an agent approves and forgets to pay. Reviewing a plan is easier when it lists its assumptions, so ask for them.
3. **A flaw found in the plan costs nothing to fix.** Each of these would have surfaced halfway through the build as a failing test, a stuck claim or a crashed run, and cost a round of fixes.
4. **Set the effort before planning.** Planning is where extra reasoning pays off most. For quick jobs, such as explaining a git command, a lower effort is fine.
5. **Comparing two plans is a good review technique.** Asking Claude "what's different, and why" turned two long documents into a short list of decisions I could actually judge.

This ties in with my other contribution, `karpathy_code_standards.md`. Karpathy's first principle, "think before coding: state your assumptions", is what extra high effort did here without being asked.
