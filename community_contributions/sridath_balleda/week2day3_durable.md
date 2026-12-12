# Week 2 Day 3: my durable state build

My build of the Week 2 Day 3 brief (`docs/DURABLE.md`), on top of my own harness build from Week 1 Day 5.

- The work: https://github.com/sridathballeda/undercover/tree/week2day3-sridath
- The plan it followed, with what each live check found: https://github.com/sridathballeda/undercover/blob/week2day3-sridath/docs/PLAN_DURABLE.md

## What it builds

- **Payout rules in the backend.** The Week 2 Day 1 lab's payout rules become `calculate_payout`, which works out the payout from the claim's own policy, so the model can't use another policy's limits.
- **Supabase.** The backend moves to SQLAlchemy Core, so each query runs unchanged on SQLite in the tests and on Supabase's Postgres in an `undercover` schema, with at most 4 connections per process.
- **The claim agent as a LangGraph graph.** A hand-written `StateGraph`: the model and its tools loop, then a `decision` node reads what the backend recorded and goes to the end, to `pay`, or to `sign_off`, which waits with `interrupt()` for a handler. `PostgresSaver` saves every step, so a stopped claim carries on from its last step on its own thread.
- **Safe repeats.** The same decision or payment again returns the claim as it is, and a different one is refused, so carrying on after a restart can't pay twice. A payout over the limit is refused until a handler signs it off.
- **The agent's service.** After a sign-off on the dashboard, the backend calls a small FastAPI service, which resumes the claim's graph with the sign-off and pays it. Meanwhile the dashboard says "Signed off. The agent pays the claim next."
- **Carrying on.** `uv run -m agent` first carries on every claim in progress, and a run that stopped is carried on to its cap, not replaced.
- **Tracing.** One Langfuse session per claim and thread.

## Results

On `deepseek/deepseek-v4.1-flash` at low reasoning, on Supabase:

| Run | Claims | Time | Approved | Declined | Referred | Failed once |
|---|---|---|---|---|---|---|
| Trial, capped at 5 | 5 | about 5m, across a stop | 3 | 1 | 1 | 0 |
| The rest of the queue | 20 | 16m 41s | 11 | 4 | 5 | 1 |

The trial's run stopped after its third claim, and the next `uv run -m agent` carried it on to its five. The claim that failed once was paid on its second try. Three payouts over $1,000 waited for a handler's sign-off. Signed off on the dashboard, two were paid by the agent's service 3 and 5 seconds later. The third wasn't, until a fix from the trial: see the first takeaway. Supabase showed 8 connections during a run, against my limit of 12.

I haven't scored the decisions against `data/evals/` yet, or checked the Langfuse traces around a sign-off or a run stopped with Ctrl+C.

## Takeaways

- The tests passed throughout, but the live trial found four bugs, all where one process hands over to another:
  - Supabase closes a connection that sits idle. The agent's service waited an hour between two sign-offs, and the checkpointer's pool handed it a dead connection, so the third sign-off was never paid. The backend's pool had checked its connections from the start, and now the checkpointer's pool does too.
  - The service's work after its `202` failed where no one could see it. It now tries a claim that's still in progress twice more, and a claim it can't finish waits in progress for the next `uv run -m agent`, which paid the third claim.
  - A run carried on after a stop wrote its summary from what it knew before the stop, so it said two paid claims still waited for sign-off. The queue agent now checks where its claims stand, with a tool, before it writes the summary.
  - On Windows, output sent to a file is in cp1252, and the model's summary had a tick character in it. The command now prints in UTF-8.
- Making every write repeatable in the backend is what made carrying on simple. The graph can redo a step after a restart without deciding or paying twice.
- Keeping `record_decision` as the model's tool, and letting a `decision` node read the backend's record, keeps the graph's route in the backend's hands rather than the model's.
- An in-memory checkpointer, and a stub model that stops the way Ctrl+C does, tested a stop and a carry-on without Supabase or a real model.
