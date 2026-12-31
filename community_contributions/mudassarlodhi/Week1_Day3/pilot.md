# The claims pilot: what I did

I created the UnderCover pilot using Claude Code — a fictional travel insurer used in the AI FDE course.

I built it with a coding agent (Claude Code) over one session. It was a collaboration: the agent wrote the code, and I decided what was built, reviewed the plan and the assumptions behind it, checked the running product in a browser, and signed off on the payments that needed human approval. Below is what I did and what came of it.

## What I did

1. Installed the Claude CLI to access Claude Code.
2. Configured Claude Code for a pay-as-you-go strategy using my OpenRouter API key (since I didn't have a Claude Code subscription).
3. Updated the Claude Code JSON configuration with the required API keys.
4. Forked the UnderCover repository, cloned it locally, and opened it in VS Code.
5. Used **Claude Fable** to generate the 6-stage implementation plan and saved it in `plan.md` (available in this repository).
6. Reviewed the 6-stage plan and its underlying assumptions.
7. Created a new feature branch for the pilot implementation.
8. Switched Claude Code's custom Sonnet model to `deepseek/deepseek-v4.1-flash-1017` to save tokens, since a high-reasoning model wasn't necessary once the detailed plan was ready.
9. Executed the build, which took about 1 hour and cost ~$1 to complete the entire pilot.
10. Explicitly prompted the agent to add the data seed/reset command (`POST /api/reset`), which it had initially missed.
11. Ran the test suites across the backend, agent, and frontend — all passed (**41 Python tests** with 99% coverage, **16 dashboard tests** with 97% statement coverage).
12. Started the project locally, tested the agent from the CLI, and verified the flow in the browser.
13. Created a standalone repository and pushed the feature branch directly to `main` instead of pushing to the forked repo.
14. Cleaned up unused labs and community files before pushing the final changes.

**Repository:** [mudassarlodhi/undercover-travel-agent-fde](https://github.com/mudassarlodhi/undercover-travel-agent-fde)

## What was unique

- **Model routing & cost optimization:** Paired a high-reasoning model (**Claude Fable**) for architecture and planning with a low-cost model (**DeepSeek**) for execution, keeping total token costs around **$1**.
- **Pay-as-you-go setup:** Integrated Claude Code with OpenRouter to bypass fixed monthly subscriptions while maintaining full CLI agent capabilities.
