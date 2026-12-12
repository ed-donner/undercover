# UnderCover pilot: running the agent on Ollama, Cerebras or RunPod

By Rishit Shah

The code is in my fork, on [rishit-week1day3-feedback](https://github.com/rishits85/undercover/tree/rishit-week1day3-feedback), planned in `docs/PLAN_PROVIDERS.md`. It builds on my pilot with feedback, reruns and retries, and goes with Week 1 Day 4: open-source models, local models and token cost.

## What I added

**Choose where the model runs with `MODEL_PROVIDER`.** OpenRouter stays the default, so nothing changes when it isn't set.

| `MODEL_PROVIDER` | Where | Default model | Needs |
| --- | --- | --- | --- |
| `openrouter` | OpenRouter | `openai/gpt-6-luna` | `OPENROUTER_API_KEY` |
| `ollama` | A local Ollama server | `qwen3.5:4b` | Ollama running; `OLLAMA_BASE_URL` for another machine |
| `cerebras` | Cerebras | `gpt-oss-120b` | `CEREBRAS_API_KEY` |
| `runpod` | A RunPod Serverless vLLM endpoint | set in `MODEL_NAME` | `RUNPOD_API_KEY`, `RUNPOD_ENDPOINT_ID` |

```
MODEL_PROVIDER=ollama uv run -m agent CLM-1001
MODEL_PROVIDER=cerebras uv run -m agent
```

**Errors that name the provider.** The 429 and 402 rules from my retry work apply to every provider, and the messages say which one. When the provider can't be reached, such as Ollama not running, the claim is marked Failed and the batch stops, instead of failing every claim after it.

## Try it

```
git remote add rishit https://github.com/rishits85/undercover.git
git fetch rishit
git checkout -b rishit-pilot rishit/rishit-week1day3-feedback
uv sync && npm install
npm run dev
MODEL_PROVIDER=ollama uv run -m agent CLM-1001
```

## Takeaways

**One client covered all of them.** Ollama, Cerebras and RunPod's vLLM worker all serve an OpenAI-compatible API, so the change was a table of base URL, key and default model. `create_agent`, the tools, the backend and the dashboard didn't change.

**Fast and free come with a catch.** On a scratch database:

- Ollama with `qwen3.5:4b` on my laptop approved CLM-1001 for $420.00 in 24 seconds, for free.
- Cerebras with `gpt-oss-120b` worked 20 claims in 39 seconds, against 2 minutes 47 seconds for all 25 on OpenRouter with GPT-6 Luna.
- But `gpt-oss-120b` sometimes wrote its decision as a message instead of calling `record_decision`: 4 of 24 runs. The tools worked; the model just skipped the last call.

**The retry work paid off on a new provider.** Because a run that ends without a decision is marked Failed, those claims weren't lost: the next `uv run -m agent` picked them up and decided 2 of the 3. Cerebras's other model, `qwen-3.8-27b`, decided both claims I tried it on, so it's worth a full run to compare.

**Serving it yourself needs one more switch.** For RunPod I chose a Serverless vLLM endpoint over a Pod, since it scales to zero and costs nothing between runs. vLLM needs tool calling turned on (`ENABLE_AUTO_TOOL_CHOICE=true`, `TOOL_CALL_PARSER=hermes`), or the model can't call the agent's tools. The RunPod code is tested with a stub model, but I haven't run it live yet.
