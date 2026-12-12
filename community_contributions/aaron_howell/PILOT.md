# UnderCover Claims Pilot — Aaron Howell

- **Branch in fork**: https://github.com/aaronhowellai/undercover/tree/week1day3-aaron
- **Build plan**: [PLAN.md](./PLAN.md)

## What I built

Built the Week 1 Day 3 UnderCover Travel Insurance claims pilot end to end in six phases with full Python, TypeScript, and Playwright checks passing.

### Backend (`backend/`)
- FastAPI + SQLite seeded from `data/` (25 claims, policies, plans, customers, handlers, policy wording, and read-only agent instructions, never touching `data/evals/` or `claims_manual.md`).
- Every API operation has an `operation_id`, a one-line docstring, and no optional inputs.
- Enforced the $1,000 payout sign-off rule at the backend boundary: `POST /api/claims/{claim_id}/pay` returns `403` for over-limit payouts until a handler signs off via `POST /api/claims/{claim_id}/sign-off`.
- Added `uv run -m backend.seed` to rebuild the SQLite database from `data/` and reset every claim back to `waiting`.

### Agent (`agent/`)
- LangChain `create_agent` on OpenRouter (`openai/gpt-6-luna` with low reasoning effort by default, or `MODEL_NAME` if set) reaching all data and instructions exclusively through the backend API.
- Logs step-by-step progress to the backend during each claim review.
- CLI supports both `uv run -m agent` (all waiting claims in queue order) and `uv run -m agent CLM-1001` (single claim).
- Added graceful `4xx` tool error handling and automatic `RateLimitError` retry/backoff using `X-RateLimit-Reset`.

### Dashboard (`dashboard/`)
- Custom monochrome editorial design system in `docs/BRAND.md` mapped from live OpenAI web design tokens (`Inter`, `Newsreader`, `JetBrains Mono`, automatic OS light/dark theme via `prefers-color-scheme`, and semantic status pills).
- Claims queue with status filter counters, Customer full name, Claimed amount, Submitted date, fixed column widths (`table-layout: fixed` + `tabular-nums`) to prevent layout jitter, and visibility-aware live polling.
- Claim detail view with story, itemized expenses, supporting documents, policy and plan limits, customer claim history, live step-by-step agent activity, and handler sign-off controls.
- Read-only Agent Instructions page with formatted Markdown rendering for the policy wording.

### Verification
- Python (`ruff`, `pyright`, `pytest` with stub model): 16 tests passing, 97.9% coverage.
- TypeScript (`prettier`, `eslint`, `tsc`, `vitest`): 4 tests passing, 85.3% coverage.
- End-to-end (`playwright`): 4 tests covering queue loading, claim detail, the $1,000 payment block and handler sign-off flow, and read-only instructions.

## Key takeaways

1. **Enforce business rules in code, not just prompts.** Blocking payouts over $1,000 inside `pay_claim` guarantees the rule holds even when the agent calls `pay_claim` directly after approving an over-limit claim.
2. **Return `4xx` tool errors to the model instead of crashing.** During a live run, the model guessed `POL-1001` in parallel with `get_claim("CLM-1001")`. Returning the `404` message as a tool result lets the agent self-correct using the real `policy_id` (`POL-2001`) on the next turn.
3. **Plan for rate limits on batch agent runs.** Multi-step tool-calling agents make 4–5 LLM requests per claim, quickly hitting OpenRouter's 20 RPM new-account cap across a 25-claim queue. Reading `X-RateLimit-Reset` and logging a retry step keeps unattended runs reliable.
4. **Use `table-layout: fixed` for live-updating tables.** Default auto-sizing tables jitter horizontally and vertically as status pills and payouts populate during live polling; fixed worst-case widths on compact columns with a fluid `Summary` column keep the UI steady while remaining responsive.
