# Shantonav's UnderCover pilot extensions

I was using Codex CLI.

After building the pilot from [PLAN.md](../../docs/PLAN.md), I wanted handlers to start processing from the dashboard. I added a **Process claim** button beside each waiting claim. The backend reserves the claim and runs the existing agent in the background, while dashboard polling shows its activity and decision. Dashboard and CLI starts share duplicate protection, and approvals over $1,000 still require human sign-off before payment. The workflow is described in the [dashboard-trigger addendum](../../docs/PLAN_DASHBOARD_TRIGGER.md).

When a run failed and left a claim **In progress**, I needed a controlled way to try again. I added `uv run -m agent CLM-1001 --retry`, which starts a fresh attempt only after a recorded failure with no decision, preserving earlier activity. The [CLI retry extension](../../docs/PLAN.md#cli-retry-extension--explicit-retry-of-a-failed-claim) explains the safeguards.

To repeat local demonstrations, I also added `uv run -m backend.reset_claims`. With services stopped, it backs up the database, clears processing results and activity, and returns claims to **Waiting** while keeping business records. The [local reset extension](../../docs/PLAN.md#local-claim-reset-extension) covers this terminal command and its dry-run option.

These additions have automated tests, including Playwright journeys using stub models. [STATUS.md](../../docs/STATUS.md) contains operating instructions and limitations, including background runs being interrupted by backend restarts.

In week1 Day 2 lab I figured out, being an European, that mistralai/mistral-5-flash model provided relatively low cost accurate result `mistral_5_flash_medium = run("mistralai/mistral-5-flash", "medium", claims, labels)`

| Model                        | Effort | Routine | Hard | Manual |
| ---------------------------- | ------ | ------: | ---: | -----: |
| openai/gpt-6-luna            | low    |      11 |    3 |      1 |
| openai/gpt-6-luna            | high   |      28 |    8 |      0 |
| mistralai/mistral-5-flash    | medium |      14 |    5 |      0 |
| google/gemini-3.5-flash-lite | low    |      15 |    0 |      0 |

also through the local harness as well through LangChain I saw relatively better results.

| Run | LLM                          | Reasoning | Technique | Accuracy |    Cost | Speed               |
| --: | ---------------------------- | --------- | --------- | -------: | ------: | ------------------- |
|   0 | openai/gpt-6-luna            | low       | LLM       |  15 / 25 | $0.0045 | 1.9 seconds a claim |
|   1 | openai/gpt-6-luna            | high      | LLM       |  18 / 25 | $0.0069 | 4.2 seconds a claim |
|   2 | openai/gpt-6-luna            | high      | LLM       |  18 / 25 | $0.0069 | 3.9 seconds a claim |
|   3 | mistralai/mistral-5-flash    | medium    | LLM       |  19 / 25 | $0.0072 | 1.9 seconds a claim |
|   4 | google/gemini-3.5-flash-lite | low       | LLM       |  15 / 25 | $0.0311 | 1.1 seconds a claim |
|   5 | mistralai/mistral-5-flash    | low       | Agent     |  19 / 25 | $0.0175 | 5.8 seconds a claim |

## Week1 day 5 lab
For Week1 Day 5 where were building a user agent harness with Claude Code SDK, I changed the notebook to use Codex SDK instead as I have license for it. This I used using Codex CLI by asking it through a prompt `look at week1day5_lab1.ipynb under labs, it uses ClaudeCode SDK for which I do not have the anthropic key. I use Codex and have account for it. I want you to write the Codex SDK equivalent of the notebook in a new file called week1day5_lab1_CodexDSK.ipynb` 

It worked perfectly and I got 5 of 5 right 2 times that I ran it. 
