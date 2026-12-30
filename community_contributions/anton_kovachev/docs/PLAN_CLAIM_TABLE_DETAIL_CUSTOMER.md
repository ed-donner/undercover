# Plan: customer details on claims

Source: `docs/CLAIM_TABLE_DETAIL_CUSTOMER.md`. This plan is for review; no product code is changed until it is approved.

## What we are building

Show the customer's name and identifier in each row of the claims queue and on the claim detail page. The backend already stores the claim's `customer_id` and seeds customer records, including `name`, into the reference store. The queue response currently omits the customer ID, and the detail response contains the ID but not the name.

## Decisions and why

- **Keep the agent's shared claim responses unchanged.** The same claim reads serve the agent and handlers, and the pilot limits the personal data available to the agent. Add handler-only identity reads instead of adding names to `ClaimSummary` or `Claim`.
- **Return only what the screens need:** claim ID, customer ID and customer name. Do not return email, phone, address, date of birth or customer history from the new reads. No schema migration or new data source is needed.
- **Load the queue identities in one request**, keyed by claim ID, rather than one request per row. The identity list covers the same live claims as the queue, excluding evaluation copies. A separate single-claim identity read also supports a claim detail page, including evaluation copies accessible there.
- **Keep claims visible when reference data is missing.** Return the stored customer ID and a null name when the customer record or its name is missing; the dashboard shows `Name unavailable`. If the identity request fails, retain the claim view and show a clear customer-data error rather than silently presenting missing data as a valid result.
- **Use the existing handler authentication convention.** When authentication is enabled, require a valid registered-handler bearer token; an agent API key alone is not sufficient. In the existing auth-disabled demo, allow the same local access as other handler views. No change to existing shared reads or agent behavior.

## Phase 1: Customer identity data

Build a small, typed identity projection using the existing claim and reference records. Resolve names in a bounded number of database reads and keep the live queue's existing ordering and evaluation exclusion.

Todo:

1. Add a response model containing `claim_id`, `customer_id` and nullable `customer_name`; leave the existing claim models unchanged.
2. Add repository methods for live queue identities and one claim's identity. Read the stored customer ID even if the corresponding reference record is absent; look up the reference record's `name` without exposing other fields.
3. Use a batch lookup for the queue that works with both supported PostgreSQL and offline SQLite; avoid an additional database query for every claim.
4. Add repository tests for multiple claims, repeated customers, missing customer records or names, evaluation-copy exclusion from the queue, and an unknown claim.

Success criteria:

- [x] Repository tests confirm CLM-1001 resolves to CUS-3001 and Maya Patel from the seeded records, without returning other customer fields.
- [x] A missing customer record or name retains the claim and customer ID with a null name; an unknown claim is distinguishable from a missing customer record.
- [x] Queue identity retrieval excludes evaluation copies, includes all live claims, and does not issue one customer lookup per claim.
- [ ] The focused backend repository tests pass on SQLite; the existing opt-in PostgreSQL integration test is extended for this lookup and passes when a disposable `POSTGRES_INTEGRATION_TEST_URL` is supplied.

## Phase 2: Handler-only API

Expose identities separately so the dashboard can display them without changing what the claim agent receives.

Todo:

1. Add `GET /api/claims/customer-identities` for the live queue and `GET /api/claims/{claim_id}/customer-identity` for one claim. Declare the static route before the dynamic claim route.
2. Use the existing authenticated-handler dependency, preserving the auth-disabled demo behavior. Do not use shared agent-key access for these new routes.
3. Return 404 for an unknown claim on the single-claim route; return the ID and null name for a known claim whose customer record is missing.
4. Add route and authentication tests, including a signed-in handler, an unauthenticated request, an agent key without a handler token, and the auth-disabled demo. Preserve existing operation IDs, one-line docstrings and the API's required-input conventions.
5. Test the unchanged agent-accessible claim responses and agent OpenAPI document to ensure the new name fields and handler-only routes do not leak through them.

Success criteria:

- [x] With authentication enabled, both identity reads succeed for a registered handler and reject an agent key alone or an unauthenticated caller; the auth-disabled demo can use them.
- [x] The queue endpoint returns only the three identity fields for live claims; the detail endpoint returns the matching identity or 404 for an unknown claim.
- [x] Existing shared claim and customer-history API responses remain compatible and do not gain customer names or contact details; the restricted agent OpenAPI document does not expose the new routes.
- [x] Focused route and authentication tests pass, including the missing-reference case and operation metadata checks.

## Phase 3: Claims queue

Display the identity next to the correct claim without changing filtering, chart counts or navigation.

Todo:

1. Add a typed customer-identity API client and load queue identities alongside the existing claims. Match by claim ID, not array position.
2. Add a clearly labeled Customer column to `ClaimTable` showing the name and customer ID. Keep claim links and existing columns intact.
3. Distinguish loading, unavailable names and identity-request failures; do not hide claims or mistake an error for an empty queue.
4. Update queue fixtures and focused Vitest/Cypress tests for correct row association, filtering, missing names and request failure.
5. Before editing dashboard code, read the applicable Next.js guide under `dashboard/node_modules/next/dist/docs/`, as required by `dashboard/AGENTS.md`.

Success criteria:

- [x] A component test verifies two different claims show their own names and IDs, including after status filtering, and claim links still lead to the correct detail pages.
- [x] A missing name shows `Name unavailable` with the stored ID; a failed identity request shows a clear error while the queue remains visible.
- [x] Existing filters, counts and decision charts continue to use the claim list unchanged.
- [x] Focused dashboard unit and Cypress component tests pass.

## Phase 4: Claim detail

Show the same customer identity on the claim page while keeping the existing policy, history, agent activity and actions usable.

Todo:

1. Fetch the single-claim identity through the typed client and display a labeled Customer section containing the name and ID.
2. Handle loading, an unavailable name, and a failed identity request independently of the claim fetch. Continue using the claim's existing customer ID for its history.
3. Add focused tests for the correct identity, missing name, failed identity request, and the evaluation-copy detail path.

Success criteria:

- [x] The CLM-1001 page displays Maya Patel and CUS-3001 with clear labels, alongside its existing story, policy and history.
- [x] Missing customer data does not prevent the claim or its actions from rendering; a failed identity request is visibly reported.
- [x] Focused claim-detail tests pass and existing action, polling and history tests remain green.

## Phase 5: End-to-end verification and handoff

Verify the actual handler journey against the isolated demo rather than a live model or customer database.

Todo:

1. Extend `e2e/claims.spec.ts` to assert the name and ID in the CLM-1001 queue row, follow that row's link, and assert the same identity on the detail page. Cover filter behavior and a route-mocked identity failure.
2. Use Playwright MCP against `npm run dev:demo` to inspect the queue and detail in light and dark mode, including a narrow viewport. Verify labels, readability and that the table remains usable.
3. Run focused checks, then `npm run check` with the existing isolated e2e configuration and no live model calls. Do not lower coverage or disable checks.
4. Update `docs/STATUS.md` with the completed behavior and verification. During implementation, tick each criterion only after verifying it and commit each phase through the pre-commit hook; do not include unrelated work or push.

Success criteria:

- [x] Playwright e2e confirms the same name and customer ID on the correct queue row and detail page, including after filtering; the mocked identity failure leaves claims usable and displays an error.
- [x] Playwright MCP confirms both pages are readable in light and dark mode and usable at a narrow viewport.
- [ ] `npm run check` passes without live model, Supabase or Langfuse calls in the e2e profile, and without reduced thresholds.
- [ ] `docs/STATUS.md` records the feature and any verification that could not be run; all completed phases are committed with hooks enabled and no push.

Verification note: `npm run check` reaches Playwright but two existing payout
assertions expect the gross amounts rather than the current $50-deductible
payments. The durable suite has the same pre-existing expectation in one test.
The customer-specific browser tests pass. PostgreSQL verification was skipped
because no disposable `POSTGRES_INTEGRATION_TEST_URL` was supplied.

## Out of scope

Customer editing, contact information, a customer directory or search, changes to claim decisions, and changes to agent access. No AWS resources are created or deleted.
