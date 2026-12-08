import { vi } from "vitest";
import type { Claim, ClaimSummary } from "./api";

export function mockBackend(routes: Record<string, unknown>) {
  const fetchMock = vi.fn((path: string) =>
    Promise.resolve(
      new Response(JSON.stringify(path in routes ? routes[path] : {})),
    ),
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

export const waitingClaim: ClaimSummary = {
  claim_id: "CLM-1001",
  customer_id: "CUS-3001",
  customer_name: "Maya Patel",
  claim_type: "trip_delay",
  summary: "Flight home canceled",
  amount_claimed: 420,
  submitted_on: "2026-06-24",
  status: "waiting",
  decision: null,
  payout: null,
};

export const fullClaim: Claim = {
  ...waitingClaim,
  policy_id: "POL-2001",
  incident_date: "2026-06-18",
  incident_location: "Rome, Italy",
  story: "My flight home from Rome was canceled.",
  items: [
    { description: "Airport hotel", category: "accommodation", amount: 245 },
  ],
  documents: [
    { name: "Hotel receipt", type: "receipt", content: "One night: $245.00." },
  ],
  reason: null,
  policy_section: null,
  decided_at: null,
  signed_off_by: null,
  signed_off_at: null,
  paid_amount: null,
  paid_at: null,
};
