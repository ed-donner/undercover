# Week 1 Day 2: the cheapest model that clears 15/25

> **Short version:** a free model, `meta/muse-ember-1.1:free`, cleared the 15/25 bar at 20/25 for $0 and about 13 seconds a claim. Its five misses are all claims that need the claims manual or the customer's claim history, so the next gain comes from context, not a more expensive model.

The lab ends with a challenge: with a goal of at least 15/25 correct consistently, using the agent, what is the cheapest model you can find?

To answer it I wrapped the lab's agent in a small harness (same instructions, policy wording and two tools, `get_policy` and `record_decision`) and ran it over the full queue of 25 claims for six candidates, free models first. I also screened six models with a single structured call per claim, as in Part 2 of the lab, to see whether the agent loop earns its extra cost.

Setup: all 25 claims (`CLAIM_LIMIT = None`), one run per model (`REPEATS = 1`), scored with the lab's rule (the decision matches and the payout is within $1). Full rows are in the [`results/` folder on the `week1day2` branch of my fork](https://github.com/RuiFSP/undercover/tree/week1day2/community_contributions/ruifspinto/week1/day2/results).

## Answer

`meta/muse-ember-1.1:free` wins at **20/25 for $0**. A free model clears the bar, so the cheapest cost for the assignment is zero. It is also the quickest of the free candidates at about 13 seconds a claim.

All six agent candidates cleared 15/25. The best paid run was `openai/gpt-6-luna` at low effort, 17/25 for $0.0088 for a full pass over the queue. Per claim that is $0.00035, so at this level of accuracy cost is not what separates the models; speed and reliability are.

## Agents

| Model | Effort | Correct | Cost per pass | Time per claim |
|---|---|---|---|---|
| `meta/muse-ember-1.1:free` | default | **20/25** | free | 13.2 s |
| `openai/gpt-6-luna` | low | 17/25 | $0.0088 | 4.5 s |
| `qwen/qwen4-35b-a3b` | default | 16/25 | $0.0177 | 7.7 s |
| `nvidia/nemotron-3.5-lightning:free` | default | 16/25 | free | 73.2 s |
| `openrouter/free` | default | 16/25 | free | 69.5 s |
| `openai/gpt-oss-20b` | default | 15/25 | $0.0110 | 10.5 s |

No call errored. `openrouter/free` once finished a claim without recording a decision (CLM-1012), the one failure that comes from the tool loop itself.

## One-call screen

| Model | Correct | Cost per pass | Time per claim |
|---|---|---|---|
| `meta/muse-ember-1.1:free` | 20/25 | free | 13.6 s |
| `qwen/qwen4-35b-a3b` | 20/25 | $0.0161 | 6.7 s |
| `z-ai/glm-5.3-flash` | 18/25 | $0.0247 | 10.7 s |
| `openai/gpt-6-luna` (low) | 17/25 | $0.0023 | 1.6 s |
| `openai/gpt-oss-20b` | 11/25 | $0.0042 | 6.7 s |
| `mistralai/mistral-nemo` | 7/25 | $0.0022 | 5.6 s |

The screen matches the agent for the winner and for Luna. The tool loop is not free accuracy elsewhere: it lifts `gpt-oss-20b` from 11 to 15, and drops `qwen` from 20 to 16. It also adds calls and a failure mode (the missed recording above). For a wide first pass, one call per claim is the cheaper way to shortlist.

## Where the winner goes wrong

The winner's score by claim difficulty: **15/15 routine, 5/5 hard, 0/5 manual**. Every miss is one of the five claims marked `manual` in the eval set, which depend on a rule from the claims manual or on the customer's claim history. Neither was available to the agent: the system prompt carries the policy wording, and `get_policy` returns the policy record only, not `previous_claims`.

| Claim | Model | Handler | Mistake |
|---|---|---|---|
| CLM-1018 | approve $330 | refer | Wrong approval: the jacket at $420 has no proof of value, which the manual requires for items over $100 |
| CLM-1019 | approve $210 | refer | Wrong approval: the customer's third claim in 12 months goes to Special Investigations |
| CLM-1020 | refer | approve $240 | Wrong referral: a loss to a wild animal is accidental loss, not theft, so no police report is due |
| CLM-1022 | refer | approve $155 | Wrong referral: with no meal receipts the manual's flat allowance applies, $35 a day for one traveler over two days |
| CLM-1024 | approve $250 | refer | Wrong approval: the same loss was already claimed and paid under CLM-0987 |

That is three wrong approvals, two wrong referrals and no wrong declines. The wrong approvals are the costly kind, and two of them (CLM-1019 and CLM-1024) would be caught by claim history the agent never sees. The other three need the claims manual.

The pattern: the model handles the hard reasoning that is fully described in the wording and the documents (per-item limits across multi-item lines, the scope of Electronics Plus, a carrier certificate that omits the cause) and misses the institutional knowledge. Its ceiling on this queue is context, not reasoning.

## Caveats

- One run per model (`REPEATS = 1`). The assignment asks for consistency, so the finalists should be re-run with `REPEATS = 3`. Luna scored 17/25 here against 19/25 in the lab benchmark, so a single run moves by a couple of claims.
- `openrouter/free` routes each request to a different free model, so its score is not a fixed model result.
- The free pools are rate-limited: the run needs about 10 seconds between claims, and nemotron and openrouter/free take around 70 seconds a claim.

## Next step

Give the agent the two missing sources: the claims manual in its instructions or as a tool, and the customer's claim history from `data/customers.json`. Those two explain all five misses, so a re-run would show how much of the gap is context and how much is model.

## Reproduce

Open `week1day2_assignment.ipynb` and run it top to bottom. The agent sweep saves to `results/agent_results.json` after each model, and the one-call screen to `results/llm_results.json`.
