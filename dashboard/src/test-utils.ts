import { vi } from "vitest";
import type { Claim, ClaimSummary } from "./api";

type Route = (() => Response) | object;

/** Stub fetch so that each "METHOD /path" key answers with its JSON body. */
export function mockApi(routes: Partial<Record<string, Route>>) {
  const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = input instanceof Request ? input.url : input.toString();
    const route = routes[`${init?.method ?? "GET"} ${url}`];
    if (route === undefined) {
      return Promise.resolve(
        Response.json({ detail: `No route ${url}` }, { status: 404 }),
      );
    }
    return Promise.resolve(
      typeof route === "function" ? route() : Response.json(route),
    );
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

export const summary = (overrides: Partial<ClaimSummary>): ClaimSummary => ({
  claim_id: "CLM-1001",
  customer_name: "Maya Patel",
  claim_type: "trip_delay",
  summary: "Flight home canceled by the airline",
  submitted_on: "2026-06-24",
  amount_claimed: 420,
  status: "waiting",
  decision: null,
  payout: null,
  ...overrides,
});

export const claim = (overrides: Partial<Claim>): Claim => ({
  claim_id: "CLM-1001",
  policy_id: "POL-2001",
  customer_id: "CUS-3001",
  claim_type: "trip_delay",
  submitted_on: "2026-06-24",
  incident_date: "2026-06-18",
  incident_location: "Rome, Italy",
  summary: "Flight home canceled by the airline",
  story: "My flight home from Rome was canceled.",
  items: [
    { description: "Airport hotel, one night", category: "hotel", amount: 245 },
    { description: "Dinner and breakfast", category: "meals", amount: 95 },
    { description: "Taxis", category: "transport", amount: 80 },
  ],
  amount_claimed: 420,
  documents: [
    {
      name: "Meridian Air cancellation notice",
      type: "carrier_report",
      content: "Flight MA 611 was canceled because of crew availability.",
    },
  ],
  status: "waiting",
  decision: null,
  payout: null,
  reason: null,
  policy_section: null,
  decided_at: null,
  signed_off_by: null,
  signed_off_at: null,
  paid_amount: null,
  paid_at: null,
  ...overrides,
});
