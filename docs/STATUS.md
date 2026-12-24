# Status

Pilot implementation in progress. Phase 1 is complete: SQLite persistence, allowlisted seed import for 25 claims, backend-owned instructions and exact USD amount validation. The workflow API, claims agent and handler dashboard are next.

`npm run check:python` passes: 14 tests, 99% coverage. Initialization tests use temporary databases and confirm source order and persistence across reopening.

The existing `npm run dev` still starts the health-only backend and dashboard. No claims are processed yet. The dashboard-trigger addendum is not being implemented.
