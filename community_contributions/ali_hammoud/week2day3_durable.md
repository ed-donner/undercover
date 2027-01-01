# Week 2 Day 3: sign-offs that resume the agent, and claims that survive a restart

My build of `docs/DURABLE.md`, starting from `week2day3-start`, with Claude Code. The code is on my fork: https://github.com/alihammoud17/undercover/tree/ali_hammoud-durable

## What I built

Claude Code wrote the plan in `docs/PLAN_DURABLE.md`, then built its six phases with a commit for each:

1. The payout rules in the backend, as a tool for the claim agent.
2. A Langfuse session for each claim and its thread.
3. The records on Supabase through SQLAlchemy Core, with SQLite still used by the tests.
4. The claim agent as a hand-written LangGraph graph, checkpointed after every step, with repeated decisions and payments treated as done.
5. A pause with `interrupt()` for payouts over $1,000, and a small agent service that resumes the claim when a handler signs off.
6. A live run, its fixes and the documents.

## What the live run caught that the tests had not

- **A killed claim did not resume.** I checked `next` on the saved state to see whether the graph had finished. It is also empty when the process dies between a node's writes and the next checkpoint. Checking `tasks` fixed it.
- **Traces went missing from the session.** Langfuse's LangChain handler reads the session id from metadata only on a top-level run. In a queue run the claim graph is nested inside a tool, so I moved to `propagate_attributes`.
- **Payment was slow to show.** The larger claim took 5.4 seconds from sign-off against a target of 5. Building the graph once in the service and refreshing the page faster while a payment is due brought a fresh run to 4.4.

## Results

`uv run -m agent --cap 5` with `deepseek/deepseek-v4.1-flash`: CLM-1001 approved and paid $420, CLM-1008 ($2,240) and CLM-1011 ($1,150) approved and waiting for sign-off, CLM-1018 referred and CLM-1010 declined. I have not scored these against the answer key, and I ran it on macOS only.

`npm run check` passes with no `.env`: 160 Python tests, 34 dashboard tests and 7 Playwright tests.

## What I took away

A test with a stand-in can agree with a wrong assumption. My tracing test passed because its fake handler read metadata that the real one ignores. It now runs the real Langfuse handler with an in-memory exporter.
