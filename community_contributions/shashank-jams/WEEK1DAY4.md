# ResumeScreener: Week 1 Day 4, open-weight models on Ollama and on vLLM

I ran my Day 3 pilot agent ([PILOT.md](PILOT.md)) unchanged on six setups and scored each against the answer key: two small models on Ollama on my Mac, the same two on vLLM on a rented Runpod GPU, and two bigger 4-bit mixture-of-experts models on that GPU. The notebook with the charts and confusion matrices is in my fork: https://github.com/shark79/undercover/blob/week1day3-shashankj/community_contributions/shashank-jams/labs/week1day4challenges.ipynb

## Setup

- **The task.** The full agent loop over the 25-application queue: tool calls to read the application, the job description and the rubric, a score, and a structured screen submitted to the backend. Each setup gets its own fresh database. A screen is right when its decision, knock-outs, critical ratings and score band all match the answer key.
- **Ollama.** `qwen3.5:4b` and `gemma4:e4b` on my Mac, with a 32k context through a Modelfile alias. Ollama's default of 4,096 tokens cuts off the rubric.
- **vLLM on Runpod.** One RTX PRO 4500 Blackwell (32 GB, $0.72 an hour) running `vllm/vllm-openai:v0.34.0`, with the `qwen3_coder` or `gemma4` tool-call parser. The cost counts the pod's startup and model load, and each pod was deleted after its run. The four runs cost $1.34 in all.
- **The script.** `scripts/benchmark.py` points the agent at any OpenAI-compatible server through `MODEL_BASE_URL` and `MODEL_NAME`, and records each screen, its timing, its tokens and its tool calls.

## Results

| Setup | Every check right | Screened | Malformed tool calls | Seconds an application | Cost for the queue |
|---|---|---|---|---|---|
| qwen3.5:4b, Ollama | 4 / 25 | 12 | 176 of 347 (51%) | 190 | $0 |
| gemma4:e4b, Ollama | 8 / 25 | 17 | 43 of 147 (29%) | 86 | $0 |
| qwen3.5:4b, vLLM | 12 / 25 | 23 | 9 of 182 (5%) | 91 | $0.56 |
| gemma4:e4b, vLLM | 10 / 25 | 19 | 55 of 191 (29%) | 33 | $0.20 |
| Qwen3.6-35B-A3B 4-bit, vLLM | 19 / 25 | 25 | 4 of 168 (2%) | 35 | $0.24 |
| Gemma-4-26B-A4B 4-bit, vLLM | 7 / 25 | 11 | 413 of 533 (77%) | 63 | $0.35 |

For reference, `openai/gpt-6-luna` at low effort on OpenRouter got 22 of 25.

## Why so many applications got no screen

None of the runs crashed. The models kept getting the format of `submit_screen`'s arguments wrong, so the tool never ran. After a few rejected calls they gave up and wrote the decision in a chat reply instead.

- `submit_screen` takes one nested object, `{"screen": {...}}`. qwen3.5:4b on Ollama left out the `screen` wrapper on 162 of its 187 calls. On vLLM the same model got 33 of 34 right.
- `calculate_score` takes plain numbers, but `submit_screen` takes `{rating, evidence}` for each criterion. gemma4:e4b on Ollama sent `calculate_score` the second shape on 24 of its 26 calls. Gemma-4-26B did the same on vLLM and kept repeating the call, which is why it made 533 calls.

## Takeaways

- The serving stack matters as much as the model. vLLM's tool-call parser for each model family turns the model's raw output into valid arguments far more often than Ollama's general one.
- A bigger model isn't automatically better. Gemma-4-26B scored below its 4B sibling because it got stuck on one wrong argument shape.
- Qwen3.6-35B-A3B at 4-bit came closest to the frontier model: 19 of 25 at 35 seconds an application, for $0.24 for the queue.
- Count tool-call failures as well as accuracy. An application with no screen isn't a wrong decision; the harness failed.
- The fix belongs in the harness, which is the next build: flatter tool arguments, one ratings shape for both tools, and short error messages the model can act on.
