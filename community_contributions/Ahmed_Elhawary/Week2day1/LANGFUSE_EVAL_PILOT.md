# The Langfuse and evals pilot

How we measure whether an AI agent decides claims as well as our handlers, using the `UnderCover.Evals` project (`evals/`) and Langfuse.

- **Business readers:** Part 1 covers why we do this, what the scores mean and what is still to decide.
- **Developers:** Part 2 covers how to run it and how it works.

As of December 22, 2026.

- **Repository:** [github.com/AhmedHawary1986/MyUnderCover](https://github.com/AhmedHawary1986/MyUnderCover)
- **Contact:** [Ahmad.hwry@gmail.com](mailto:Ahmad.hwry@gmail.com)

## Summary

- `UnderCover.Evals` gives an agent 25 harder claims that our handlers have already decided, and scores its answers against theirs.
- It compares two versions of the agent: **Baseline**, which works out each payout itself, and **Payout tool**, which calls UnderCover's payout rules in code.
- Langfuse stores the claims, everything the agent did on each one, and the scores, so that runs can be compared and mistakes investigated. The evaluation also runs without it.
- **Where we are:** both versions matched our handlers on all 5 claims of the small trial, for $0.02 in total. That shows the evaluation works. It is too few claims to choose a version, and the full 25 have not been run.
- **Next:** agree the cost figures and pass marks below, then run all 25 claims three times.

# Part 1: Business

## Why we need it

Our goal is to handle claims straight through, as accurately as our handlers do (`docs/SPEC.md`). Before we change the agent's model, instructions or tools, we need to know whether the change helps. Trying a few claims by hand cannot show that: the same agent can answer the same claim differently on another day, and a change that fixes one claim can break another.

| Question | Where the answer is |
| --- | --- |
| Does the agent decide as our handlers do? | `decision_accuracy`, `accuracy`, `kappa` |
| Does it pay claims it should not? | `precision` |
| What would its mistakes cost us? | `cost_of_mistakes` |
| How much work does it take off the handlers? | `straight_through` |
| What does it cost to run? | `llm_cost` |
| Why did it get a claim wrong? | The claim's trace in Langfuse |

## What the scores mean

| Score | Meaning | Better |
| --- | --- | --- |
| `decision_accuracy` | Share of claims with the same decision as the handler: approve, decline or refer | Higher |
| `accuracy` | Share with the same decision and a payout within $1 | Higher |
| `precision` | Of the claims the agent approved, the share the handler approved too | Higher |
| `recall` | Of the claims the handler approved, the share the agent approved too | Higher |
| `kappa` | Agreement with the handlers beyond chance: 1 is perfect, 0 is no better than chance | Higher |
| `cost_of_mistakes` | Estimated dollars lost to mistakes, added up over the run | Lower |
| `straight_through` | Share the agent approved or declined without referring, whether right or wrong | See below |
| `llm_cost` | Dollars paid for the model, added up over the run | Lower |

No score is enough by itself. These two simple strategies on the 25 claims show why:

| Strategy | `decision_accuracy` | `kappa` | `straight_through` | `cost_of_mistakes` |
| --- | --- | --- | --- | --- |
| Approve everything | 56% | 0 | 100% | Depends on the amounts paid |
| Refer everything | 24% | 0 | 0% | $950 |

- An agent must beat both to be useful. In particular, one whose mistakes cost more than $950 does worse on that score than sending every claim to a handler.
- Our handlers refer 6 of the 25 claims, so a perfect agent scores 76% on `straight_through`. A higher figure means it decided claims it should have referred.

## What a mistake costs

| Mistake | Cost used |
| --- | --- |
| Approves a claim the handler declined or referred | The full amount the agent would pay |
| Approves correctly with the wrong amount | The difference, over or under |
| Declines a claim the handler approved or referred | $1,500 |
| Refers a claim the handler approved or declined | $50 |

**The $1,500 and $50 are placeholders.** The business has not agreed them, and they decide which version looks cheaper. Until it does, use `cost_of_mistakes` only as a rough guide.

## Results so far

| Run | Claims | Baseline | Payout tool | Model cost |
| --- | --- | --- | --- | --- |
| December 22, 2026, small trial | 5 | 5 of 5 right | 5 of 5 right | $0.02 for both |
| Full set | 25 | Not run | Not run | About $0.10 expected for both |

The expected cost scales up the small trial, so treat it as a rough guide. Three runs of each version would cost about $0.30.

## What the pilot does not show

- **It does not test the product agent.** The evaluation has its own simpler agent, which gets the whole policy wording in its prompt. The product agent looks up sections of the wording and the claims manual, checks the claim history, and pays claims. A good score here is evidence about the model and the payout tool, not approval to release the product agent.
- **The comparison is not only about arithmetic.** The payout tool applies two rules from the claims manual that are not in the policy wording: $350 a night for hotels, and $35 per traveler a day for meals without receipts. The baseline is never told them. If the tool wins on trip delay claims, that knowledge may be the reason.
- **25 claims is a small sample.** One claim is 4 percentage points, so a difference of one or two claims may be chance.
- **The handlers' decisions are taken as right.** Where the agent disagrees, the handler's decision deserves a second look too.

## Data and privacy

With Langfuse on, these leave our systems and are stored by Langfuse:

- the full claim, including the customer's story and documents, and the policy record
- the prompts, the model's replies, and every tool call and result
- the handlers' decisions, payouts and reasons, from the evals only

The product agent's traces also include whatever its tools return, such as claim history. The model provider, through OpenRouter, receives the prompts whether Langfuse is on or off.

All of today's data is invented, so the pilot carries no customer risk. **Nothing is masked before it is sent.** Before any real claim is traced, we need to:

1. Choose the hosting: Langfuse Cloud in an [EU, US, Japan or HIPAA region](https://langfuse.com/docs/observability/sdk/overview), or Langfuse on our own servers.
2. Mask or leave out personal data. Langfuse's own masking option is in its Python and JavaScript SDKs, which we do not use, so we would write this ourselves.
3. Set how long traces are kept and who can see them.
4. Get agreement from whoever is responsible for data protection.

## Langfuse Cloud plans

| Plan | Price a month | Usage included | History you can view |
| --- | --- | --- | --- |
| Hobby | Free, 2 users | 50,000 units | 30 days |
| Core | $29 | 100,000 units | 90 days |
| Pro | $199 | 100,000 units | 3 years |

These figures were looked up on December 22, 2026. Check the [pricing page](https://langfuse.com/pricing) before buying. Hobby is a sensible start for the pilot. Its limit on history is a reason to keep a copy of important results, and automatic deletion after a set period needs Pro or Enterprise.

## Proposed pass marks

These are suggestions for the head of claims operations to change or accept, best settled before the full run. Each applies to the average of three runs on all 25 claims.

| Measure | Proposed pass mark |
| --- | --- |
| `accuracy` | At least 90% |
| `precision` | At least 95% |
| `kappa` | At least 0.8 |
| `cost_of_mistakes` | Well below $950, using the agreed costs |
| Claims that failed to run | None |

Adopt the payout tool if it passes, beats the baseline on `accuracy` and does no worse on `precision`. If the two are close, more claims are needed before deciding.

## Decisions needed

| Decision | Suggested owner |
| --- | --- |
| The cost of a wrongful decline and of a needless referral | Head of claims operations |
| The pass marks | Head of claims operations |
| Whether the product agent gets the payout tool, after the full run | Head of claims operations and IT |
| Hosting, retention and masking, before any real data | IT and data protection |

# Part 2: Technical

## Running it

The evals need `OPENROUTER_API_KEY` in `.env`. They do not need the backend, the dashboard or SQL Server. Run them from the repo root:

```powershell
dotnet run --project evals -- --tiny      # 5 claims
dotnet run --project evals                # all 25 claims
dotnet run --project evals -- --times 3   # all 25, averaged over 3 runs
```

Every command runs both experiments and calls the model, which costs money. The options can be combined.

To turn on Langfuse, create a project there, make a pair of API keys in it, and set these in `.env`, which git ignores:

| Variable | Value |
| --- | --- |
| `LANGFUSE_ENABLED` | `true`. Anything else turns Langfuse off |
| `LANGFUSE_BASE_URL` | The address of your region or server, such as `https://cloud.langfuse.com` (EU) or `https://us.cloud.langfuse.com` (US) |
| `LANGFUSE_PUBLIC_KEY` | The project's public key |
| `LANGFUSE_SECRET_KEY` | The project's secret key |
| `MODEL_NAME` | Optional. The default is `deepseek/deepseek-v4.1-flash` |

A variable already set in the shell wins over `.env`. The same settings turn on tracing for the product agent.

The exit code is 0 when every claim was scored, even if answers were wrong, and 1 when any claim failed to run or the options were not understood.

## How it works

```text
data/evals/harder + policy wording + plans
                 |
                 v
          ExperimentRunner ----> EvalAgent ----> AgentHarness ----> OpenRouter
           |            |                             |
           |            | dataset, scores             | traces
           v            | (REST)                      | (OpenTelemetry)
        console         +---------> Langfuse <--------+
```

1. `Program.cs` loads the claims, policies and handlers' decisions.
2. With Langfuse on, `HarderClaimsDataset` saves all 25 claims as the dataset `harder-claims`, even with `--tiny`. Each item's id is the claim id, so uploading again updates it.
3. `ExperimentRunner` gives each claim to `EvalAgent`, one at a time, in a new conversation. The agent sees the claim, the policy record and the policy wording, but never the handler's decision.
4. The agent calls `record_decision`. The first valid decision is final, and an approval needs a payout above zero. If it records nothing, the claim counts as a referral.
5. The answers are scored and printed. With Langfuse on, each run's scores are sent when that run ends.
6. After all the runs, a comparison of the two experiments is printed.

| Part of `evals/` | Responsibility |
| --- | --- |
| `Program.cs`, `EvalCommand.cs` | Set-up and command-line options |
| `EvalData.cs` | Loads the claims, answers, plans and wording |
| `EvalAgent.cs` | Decides one claim, with or without the payout tool |
| `ExperimentRunner.cs` | Runs an experiment on every claim |
| `Tools/` | `record_decision` and `calculate_payout` |
| `Payout/` | The payout rules in code |
| `Scoring/` | Scores, cost of mistakes and the console report |
| `Langfuse/` | The API client, the dataset, and the traces and scores of a run |

The evals share the product agent's harness, model settings and tracing (`agent/Harness/`), so both call the model in the same way. The product agent never refers to the evals, and a test in `agent.Tests/ArchitectureTests.cs` checks this.

## The payout tool

The model picks the benefit, sorts the covered items into lines and says what others have already paid. `PayoutRules` then does the calculation, in this order:

1. Apply the limits to each line: per item, electronics, hotel nights, meals without receipts, and $100 for all cash.
2. Subtract what others have paid or refunded.
3. Subtract the deductible, where it applies to the benefit.
4. Cap the total at the plan's maximum for the benefit. For cancellation and interruption, the trip cost is also a cap.
5. Return the steps, the payout, never below zero, and whether it needs sign-off (over $1,000).

The tool cannot correct a wrong choice by the model, such as including an excluded item. Nor does the code force the agent to record the amount the tool returned.

## What Langfuse stores

There is no Langfuse SDK for .NET that covers datasets and experiments, so we use two routes:

| Route | Endpoint | Carries |
| --- | --- | --- |
| OpenTelemetry | `api/public/otel/v1/traces` | Traces, with the experiment's details as attributes |
| REST | `api/public/v2/datasets` | The dataset |
| REST | `api/public/dataset-items` | Each claim with the handler's decision |
| REST | `api/public/scores` | All of a run's scores, in one request |

Langfuse Cloud removed the call that linked traces to a dataset in November 2026. It now builds an experiment from `langfuse.experiment.*` attributes. `ExperimentRecorder` sets them on each claim's top span, and `TraceContextProcessor` copies the ones every span needs down to the spans inside.

Each claim is one trace:

```text
experiment-item-task          the claim, the expected answer and the agent's answer
└── invoke_agent EvalAgent    the conversation
    ├── chat                  each model call: prompt, reply, tokens, cost
    └── execute_tool          each tool call: arguments and result
```

Scores are kept at two levels:

- **On each claim:** `right` (1 or 0) and `mistake_cost`.
- **On the whole run:** the eight scores in Part 1. One with no meaning for the run is left out, such as `precision` when nothing was approved.

Each run is named after its experiment and start time, such as `Payout tool - 2026-12-22T10:15:00.000Z`. With `--times 3`, Langfuse gets three separate runs per experiment. The average appears only on the console.

Traces from the evals are in the Langfuse environment `sdk-experiment`. Those from the product agent carry no environment and are grouped in sessions named `run-<id>`.

## Reading a run

1. **Check that every claim was scored.** The console prints `25 of 25 claims scored`. Failed claims are left out of the scores, which makes the run look cheaper and can make it look better.
2. **Compare the two experiments** in the console table, or side by side in Langfuse.
3. **Look at the confusion matrix** for the kind of mistake. Wrong approvals and wrong declines matter most.
4. **Open the wrong claims in Langfuse** by finding those where `right` is 0. Read the rationale first, then the tool calls.
5. **Name the cause:** a misread rule, a missed document, wrong arithmetic, a wrong input to the tool, or a questionable handler decision. Fix causes, not single claims.

Compare only runs on the same claims and the same model. Neither the run name nor its description records the model or the code version, so note both. The model does appear on each model call in the trace.

## When something goes wrong

| What you see | Cause | What to do |
| --- | --- | --- |
| `OPENROUTER_API_KEY is not set` | No key in `.env` or the shell | Add it |
| `LANGFUSE_... is not set` | Langfuse is on but a setting is missing | Set it, or set `LANGFUSE_ENABLED=false` |
| `Langfuse refused ... with 401` | Wrong keys, or keys from another region | Check that the keys and `LANGFUSE_BASE_URL` belong together. The dataset is uploaded first, so this stops the program before any model cost |
| `failed, not scored` | The model failed, or took over five minutes on the claim | The other claims carry on. Run it again for a complete result |
| `Langfuse rejected ... scores` | Langfuse refused some of the scores | The program stops, so later runs and the comparison are lost. The answers so far are on the console |
| Scores but no traces | Trace export failed, which does not stop the program or print an error | Check the network, and that the server supports OpenTelemetry |

## Known limits

- The model and code version are not saved as details of the run.
- The cost of a claim that fails partway is missing from `llm_cost`.
- The claims run one at a time, so time grows with claims and repeats.
- Only the harder set is used. The held-out claims, the even harder set and the prompt injection claim are not run.
- The evals are run by hand. `npm run check` tests their code with a stub model and a stub Langfuse, and never calls either service.

## Looking after the answer key

The handlers' decisions in `data/evals/` must never reach the agent or shape its instructions. Improve the agent from the policy wording and the claims manual, and use the evals only to measure the result. Tuning against these 25 claims makes their score less meaningful, so confirm an important change on the held-out claims too.

With Langfuse on, the answers are also in the `harder-claims` dataset. Anyone with access to the Langfuse project can read them.

# Next steps

- [ ] Agree the cost of mistakes and the pass marks
- [ ] Run all 25 claims three times with Langfuse on, and add the results to this document
- [ ] Review each mistake in Langfuse and name its cause
- [ ] Decide whether the product agent gets the payout tool
- [ ] Record the model and code version on each run
- [ ] Give the baseline the two manual rules, so that the comparison measures only the tool
- [ ] Evaluate the product agent itself, including its use of the claims manual
- [ ] Settle hosting, retention and masking before tracing any real claim

The last four need a brief before they are built. See `docs/STATUS.md` for what is built today.
