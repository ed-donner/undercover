# Code standards

1. Keep it simple, do not overcomplicate.
2. Comments only when necessary.
3. Be concise: a short README and no emojis.
4. IMPORTANT: avoid overly defensive code. Handle exceptions only when necessary.
5. Use uv: ALWAYS `uv run`, NEVER `python3`.
6. TypeScript: strict mode, never `any`.
7. Keep the backend as the source of truth. The claim agent reads and changes claims through its backend operations only. Put evaluation, handler-decision, configuration, recipe and improvement operations in dedicated backend-client modules so the claim agent cannot access scores or handler labels. The dashboard uses its Supabase client for password sign-in; read and write product data through authenticated backend APIs.
8. Keep each claim in its own durable graph thread so sign-off and restart recovery stay isolated.
9. Keep each process's database connection pool at four connections or fewer.
10. The dispatcher is a no-model LangGraph fan-out. Apply concurrency at the graph invocation and use `RetryPolicy` for model rate limits and timeouts.
11. Record model cost and token usage from provider replies, and measure active claim work separately from run wall time.
12. Keep run summaries deterministic and derive them from saved claim records.
13. Store evaluation labels separately from claims and never expose the answer key to claim operations or the claim-agent service. The backend judge may read handler reasons and references for grading. The improver may receive those labels and judge checks for the evaluation set; held-out improver context contains aggregate scores only and no held-out claims, labels, reasons or judge details.
14. Treat the improver recipe as data surrounded by goal-focused instructions. Do not add claim-specific rules to the recipe or expose the held-out answer key; proposals take effect only after handler approval.
15. Keep the app as the system of record. Keep context source files read-only, and keep customer memory separate from claim history; never use memory as the authority for repeat-claim rules.
16. Record claim activity as structured kinds for tool calls, context lookups, memory search/save and refusals. Keep provenance with lookups so handlers can see where context came from.
17. Create dispatch, evaluation and improvement records in the app and commit them before invoking AgentCore. Coordinate the shared active-work slot with a database transaction and conditional update, not process-local state. Give each operation its own run or round ID; heartbeat and stop only that ID. Keep resumed claims on their own heartbeat lease.
