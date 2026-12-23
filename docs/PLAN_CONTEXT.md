# Context layer, memory and Gateway plan

Build the Week 3 Day 3 changes in five phases, one for each step in `docs/CONTEXT.md`. The context data files already in `context/` belong to data governance; serve them as provided and do not change their contents. Keep the app as the system of record, keep memory separate from claim history, and keep the agent on the laptop. Do not create or change AWS resources.

**Sidenote:** Read `labs/week3day3.ipynb` for consistency with the course, without running it. Where it differs from `docs/CONTEXT.md`, follow this brief.

Each phase will be implemented and checked in order, with its checkboxes completed and one commit at the end of the phase. Tests use stand-ins and never call a model, AWS, Supabase Auth or the Gateway. The live model and browser acceptance run happens only in the final phase, after one reseed.

## Phase 1: Agent tools through the Gateway and direct routes

Add a route-aware tool connection that reads its settings when each claim graph is built. With `UNDERCOVER_GATEWAY_URL`, the agent discovers and calls the app's MCP tools through the Gateway using SigV4 for `bedrock-agentcore` and AWS CLI credentials and region. Without it, keep the app route direct with the API key, and call the context MCP service directly at `UNDERCOVER_CONTEXT` or `http://127.0.0.1:8006/mcp` without signing. Keep the model-facing tool names, inputs and behavior the same across routes. Inject the active claim, policy, customer and configuration version into tool context so the model cannot supply another claim or customer's ID.

Keep app bookkeeping, security screening and referrals, run records, configuration and improver operations on the existing direct app client. Record app refusals as model-visible refusals. Convert Gateway tool errors into a recorded Gateway refusal and a model-visible refusal. Add the key-protected app bookkeeping operation for a Gateway-refused payment: it moves only an approved, unpaid claim in progress to waiting for sign-off, so the existing handler sign-off flow can complete payment.

- [x] Agent tests with a stand-in Gateway verify SigV4 route selection, Gateway-named tools, the same model-facing tools and inputs, and tool calls through that route.
- [x] Agent tests verify direct app calls use the API key and direct context calls use MCP without signing, including the default context URL and `UNDERCOVER_CONTEXT` override.
- [x] Tests verify app refusals on both routes reach the model as refusals; a Gateway refusal is recorded as the Gateway's and reaches the model as a refusal.
- [x] Backend and agent tests verify a Gateway-refused payment moves an eligible approved claim to waiting for sign-off, an ineligible claim is refused, and a handler can then sign off and pay it.
- [x] Tests verify model tools cannot choose claim/customer IDs, and app bookkeeping operations remain on the direct app client rather than becoming model tools.
- [x] Stub-model integration tests verify a claim uses the direct route and decides as before when `UNDERCOVER_GATEWAY_URL` is absent. Defer the specified live `CLM-1001` run to Phase 5 so all live checks happen after the final reseed.

## Phase 2: Context service and app migration

Add a read-only FastMCP service over the seven files in `context/`. Prepare file metadata and split both Markdown documents into numbered sections once at process startup; exclude document front matter from sections. Return each file's source system, owner and review date with its results. Expose the seven specified tools: `lookup_term`, `describe_fields`, `get_plan`, `get_claim_rules`, `search_reference_data`, `search_documents` and `read_section`. Run stateless streamable HTTP with JSON responses at `/mcp`; make it available locally through `uv run -m context` and `npm run dev`.

Add a Lambda-compatible `context.server.handler` using files from the package and no environment variables. Build a fresh FastMCP app for each Mangum invocation so two Function URL requests work in one process; accept the Function URL host while leaving the deployed Function URL's IAM authorization as its access control. Add a `context` dependency group containing only the server requirements and an isolated import check.

Update app seeding to load plans and both documents from `context/`, retaining document versions from front matter. Add `pyyaml` to the project and server dependency group if required by backend seeding. Leave the old `data/` source files intact but stop reading them. Remove the app's document search/read operations; the agent API document will contain the six remaining operations. Keep full document contents in the claim-agent instructions from the seeded documents table. Add the context service to the development startup.

- [ ] Context tool tests read the actual files and verify all seven tools, source metadata, case-insensitive term matching, the unknown-term list, field descriptions, plan/rule lookup, all-word reference search, document search provenance and section reads, including a missing section.
- [ ] Document tests verify numbered section titles and bodies are prepared once and front matter is not included as section content.
- [ ] Lambda handler tests send Function URL events with a Function URL host twice in one process: `tools/list`, then a tool call; both return successful MCP responses.
- [ ] Seeding tests verify plan rules and both document versions come from `context/`; app operations no longer read the corresponding `data/` files, and those legacy files remain unchanged.
- [ ] Agent API document tests expect exactly the six app operations: `get_claim`, `get_policy`, `get_claim_history`, `calculate_payout`, `record_decision` and `pay_claim`; instruction tests confirm both documents are still appended from the documents table.
- [ ] `npm run check:python` passes, and `npm run check:server` plus the new isolated context-group import check pass without `.env`.
- [ ] With `npm run dev` running on the direct route, a stub-model agent integration test calls context-backed tools and receives answers from the local context service without external model calls.

## Phase 3: Complete decision records

Keep the latest payout calculation for the current claim attempt. Extend `record_decision` with `decided_by`, filled by agent code rather than exposed to the model, and persist the calculation lines and payout for approvals, the actor, decision time and active claims-manual version. Persist no calculation on declines or referrals. Security-check referrals identify the security check as their maker. Keep handler sign-off attribution and time.

Validate section 14 requirements before looking up a claim, with a 422 response that names the missing item and section 14. Require a current-attempt calculation for approvals and require the recorded payout to equal that calculation. Keep the existing rule that approvals pay more than zero. Give Python and end-to-end test suites a shared helper that first records a matching calculation for their chosen payout and then submits the complete decision record.

- [ ] Backend tests verify section-14 refusals for a blank reason, section or maker; a zero-payout approval; a paid decline/referral; a missing calculation; and a payout that differs from the calculation. Each response is 422 and names section 14 and what is missing or mismatched.
- [ ] Backend tests verify a complete approval stores its calculation lines, matching payout, maker, time and current claims-manual version; a decline and a security-check referral store no calculation and preserve their maker.
- [ ] Backend tests verify a calculation from an earlier attempt cannot satisfy the current attempt, and handler sign-off still stores its handler and time.
- [ ] Shared test helpers record the matching calculation before approval decisions in Python and end-to-end suites without changing their expected payouts; backend tests may seed calculation records directly.
- [ ] Agent integration tests with the seeded backend and a stub model verify a recorded decision satisfies the complete decision record. Defer the specified live `CLM-1001` run to Phase 5 so all live checks happen after the final reseed.

## Phase 4: Customer memory

When `UNDERCOVER_MEMORY_ID` is set, attach `AgentCoreMemoryStore` from `langgraph-checkpoint-aws` to claim graphs, using the AWS CLI region while leaving checkpoints in Supabase. Save two events in code after a claim reaches a recorded decision: the claim summary, benefit, incident date and place, and items as the customer's message; then the decision, payout, section and reason as the agent's message. Use customer ID as actor and claim ID as session. Do not save story text or documents. Do not save security-check referrals or evaluation copies.

Add `search_memory(query)` only to non-evaluation claim graphs when memory is configured. Search only `/customers/<customer id>`, return memory text, and omit the current claim's summary. Keep claim history as the authority for repeat-claim rules. Update claim instructions to name context and customer memory as sources, and the improver's tool list to name the new context tools. If saving fails, log a warning and preserve the decision; return memory search failures to the model as refusals.

- [ ] Stand-in store tests verify the two correctly attributed events and their content are saved after a decision, with no story or document text.
- [ ] Tests verify nothing is saved for a security-check referral or an evaluation copy, memory search is scoped to the current customer and omits the current claim summary, and the tool is absent when memory is unset or the run is an evaluation.
- [ ] Tests verify a memory save failure leaves the decision intact with a warning and a search failure is returned as a refusal.
- [ ] Stub-model integration tests verify the claim agent works through the direct route without a memory tool when `UNDERCOVER_MEMORY_ID` is unset. No live model calls occur before Phase 5.

## Phase 5: Claim activity, documentation and acceptance

Record each app/context tool call and lookup, memory search/save, and refusal as its own claim activity kind. Preserve the tool's own name on the direct route and show `<target>___<operation>` for Gateway calls. Attach lookup details and source metadata in a shape the dashboard can group by file. Replace Sections read with a Context used panel listing distinct context lookups grouped by source file. Show the full decision record, including the calculation lines, in the decision panel. Show section-14 and Gateway refusals distinctly. Follow `docs/BRAND.md` and the dashboard's plain language.

Update `docs/SPEC.md`, `docs/TECH_STACK.md`, `docs/PROCESS.md`, `docs/CODE_STANDARDS.md`, `docs/STATUS.md` and `data/README.md` to describe the resulting product, routes, packages and commands. Update the Deployment section for the `context/` Lambda package and `context.server.handler`, the IAM-authenticated Function URL, the four agent settings (`UNDERCOVER_GATEWAY_URL`, `UNDERCOVER_CONTEXT`, `UNDERCOVER_MEMORY_ID` and AWS CLI credentials/region), and the app's existing package boundary. Keep the agent service on the laptop. Do not deploy or create AWS resources.

- [ ] Agent/API tests cover each activity kind, Gateway and direct tool names, lookup provenance, duplicate-free context lookup grouping, section-14 refusal followed by a corrected attempt, and Gateway refusal labeling.
- [ ] Dashboard tests cover activity rendering, the Context used panel grouped by source, and the complete decision panel with calculation details.
- [ ] `npm run build` succeeds; the dashboard's Claim page displays the Context used and decision panels in the built app.
- [ ] `npm run check` passes with `.env` moved aside and restored, including Python, TypeScript, Playwright, server-only and context-only import checks.
- [ ] After one `npm run seed`, start `npm run dev` with default model, direct route and memory off. Run `uv run -m agent CLM-1001` to confirm the complete decision record, then `uv run -m agent CLM-1005`, `uv run -m agent CLM-1006`, a queue dispatch at N=25 for the remaining claims, and a five-claim tiny evaluation. Confirm complete decisions and capture recorded cost for each run.
- [ ] Through the Playwright MCP server, sign in as Dana Whitfield and inspect CLM-1005 and CLM-1006. Confirm tool calls, context lookups with sources, the Context used panel and decision calculations are visible. Record the page-check result and spend in `docs/STATUS.md`.
- [ ] Confirm automated checks used stand-ins and the build created or changed no AWS resources.
