import { vi } from "vitest";
import type { ClaimSummary } from "./api";

export const QUEUE: ClaimSummary[] = [
  {
    claim_id: "CLM-1001",
    customer_id: "CUS-3001",
    customer_name: "Maya Patel",
    claim_type: "trip_delay",
    summary: "Flight home canceled",
    amount_claimed: 420,
    status: "waiting",
    decision: null,
    payout: null,
  },
  {
    claim_id: "CLM-1002",
    customer_id: "CUS-3002",
    customer_name: "Tom Okafor",
    claim_type: "baggage",
    summary: "Suitcase lost",
    amount_claimed: 1150,
    status: "waiting_for_sign_off",
    decision: "approve",
    payout: 1150,
  },
  {
    claim_id: "CLM-1003",
    customer_id: "CUS-3003",
    customer_name: "Lena Brandt",
    claim_type: "emergency_medical",
    summary: "Clinic visit",
    amount_claimed: 3800,
    status: "decided",
    decision: "decline",
    payout: 0,
  },
  {
    claim_id: "CLM-1004",
    customer_id: "CUS-3004",
    customer_name: "Sam Reyes",
    claim_type: "baggage_delay",
    summary: "Bag arrived late",
    amount_claimed: 186,
    status: "in_progress",
    decision: null,
    payout: null,
  },
];

/** Answer fetch from a table of "METHOD /path" keys; a Response answers as it is. */
export function stubApi(routes: Record<string, unknown>) {
  const fetchMock = vi.fn((path: string, init?: RequestInit) => {
    const key = `${init?.method ?? "GET"} ${path}`;
    const body = routes[key];
    if (body instanceof Response) return Promise.resolve(body.clone());
    return Promise.resolve(
      body === undefined
        ? Response.json({ detail: `${key} not found` }, { status: 404 })
        : Response.json(body),
    );
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}
