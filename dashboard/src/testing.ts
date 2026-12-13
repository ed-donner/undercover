import { vi } from "vitest";
import type { Claim, ClaimSummary, Decision, Run } from "./api";

const approval: Decision = {
  decision: "approve",
  payout: 3750,
  explanation: "Covered by the wording.",
  policy_section: "Section 7, Emergency Medical",
};

export const claim: Claim = {
  claim_id: "CLM-1003",
  policy_id: "POL-2003",
  customer_id: "CUS-3003",
  claim_type: "emergency_medical",
  submitted_on: "2026-06-24",
  incident_date: "2026-06-18",
  incident_location: "Rome, Italy",
  summary: "Broken wrist",
  story: "I fell on the stairs.",
  items: [{ description: "Hospital bill", category: "medical", amount: 3800 }],
  amount_claimed: 3800,
  documents: [{ name: "Hospital bill", type: "bill", content: "Total $3,800" }],
  state: "awaiting_sign_off",
  decision: approval,
  signed_off_by: null,
  attempts: 1,
  steps: [
    { kind: "error", text: "Attempt 1 failed: model timed out" },
    { kind: "tool", text: "get_claim CLM-1003" },
    { kind: "read", text: "Claims manual, 9. Repeat claims" },
    { kind: "reply", text: "Approved, payment waits." },
  ],
  paid: null,
};

export const summaries: ClaimSummary[] = [
  ["CLM-1001", "waiting", null],
  ["CLM-1002", "in_progress", null],
  ["CLM-1003", "awaiting_sign_off", approval],
  ["CLM-1004", "decided", { ...approval, decision: "decline", payout: 0 }],
  ["CLM-1005", "needs_handler", null],
].map(([claim_id, state, decision]) => ({
  claim_id,
  state,
  decision,
  claim_type: "trip_delay",
  summary: "A claim",
  customer_name: "Maya Patel",
  submitted_on: "2026-06-24",
  amount_claimed: 420,
})) as ClaimSummary[];

export const run: Run = {
  run_id: 1,
  started_at: "2026-12-13T09:00:00+00:00",
  cap: 4,
  todos: [
    { content: "CLM-1001 trip delay", status: "done" },
    { content: "CLM-1002 baggage", status: "in_progress" },
    { content: "CLM-1003 medical", status: "to_do" },
    { content: "CLM-1004 theft", status: "left_for_handler" },
  ],
  summary: null,
};

type Routes = Record<string, () => unknown>;

/** Stubs fetch with canned JSON by path and returns the list of calls made. */
export function stubFetch(routes: Routes): string[] {
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string, init?: { method?: string }) => {
      calls.push(`${init?.method ?? "GET"} ${path}`);
      const body = routes[path] as (() => unknown) | undefined;
      return Promise.resolve(
        body ? Response.json(body()) : new Response("{}", { status: 404 }),
      );
    }),
  );
  return calls;
}

export const background: Routes = {
  "/api/policies/POL-2003": () => ({
    policy_id: "POL-2003",
    plan: "premium",
    add_ons: ["adventure_sports"],
    purchased_on: "2026-04-22",
    trip: {
      destination: "Rome, Italy",
      departs_on: "2026-06-10",
      returns_on: "2026-06-18",
      trip_cost: 3100,
    },
    travelers: ["Maya Patel"],
  }),
  "/api/customers/CUS-3003": () => ({
    customer_id: "CUS-3003",
    name: "Maya Patel",
    customer_since: "2023-04-11",
    previous_claims: [
      {
        claim_id: "CLM-0412",
        filed_on: "2024-08-19",
        claim_type: "baggage_delay",
        summary: "Bag arrived late",
        outcome: "approved",
        amount_paid: 140,
      },
    ],
  }),
  "/api/handlers": () => [
    { handler_id: "HND-01", name: "Dana Whitfield", role: "Senior" },
    { handler_id: "HND-02", name: "Marcus Oyelaran", role: "Handler" },
  ],
};
