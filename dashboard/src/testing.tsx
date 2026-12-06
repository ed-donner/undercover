import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";
import type { ClaimDetail, ClaimSummary, Handler } from "./api";
import { App } from "./App";

export const summaries: ClaimSummary[] = [
  {
    claim_id: "CLM-1001",
    customer_name: "Maya Patel",
    claim_type: "trip_delay",
    summary: "Flight home canceled",
    amount_claimed: 420,
    submitted_on: "2026-06-24",
    status: "decided",
  },
  {
    claim_id: "CLM-1002",
    customer_name: "Sam Ortiz",
    claim_type: "baggage",
    summary: "Bag stolen",
    amount_claimed: 1150,
    submitted_on: "2026-06-25",
    status: "waiting",
  },
  {
    claim_id: "CLM-1003",
    customer_name: "Lee Chen",
    claim_type: "emergency_medical",
    summary: "Broken wrist",
    amount_claimed: 3800,
    submitted_on: "2026-06-26",
    status: "waiting",
  },
];

export const detail: ClaimDetail = {
  claim: {
    claim_id: "CLM-1001",
    policy_id: "POL-2001",
    customer_id: "CUS-3001",
    claim_type: "trip_delay",
    submitted_on: "2026-06-24",
    incident_date: "2026-06-18",
    incident_location: "Rome, Italy",
    summary: "Flight home canceled",
    story: "My flight home from Rome was canceled.",
    items: [
      { description: "Airport hotel", category: "accommodation", amount: 245 },
      { description: "Meals", category: "meals", amount: 175 },
    ],
    amount_claimed: 420,
    documents: [
      {
        name: "Cancellation notice",
        type: "carrier_report",
        content: "Flight MA 611 was canceled.",
      },
    ],
    status: "waiting",
  },
  policy: {
    policy_id: "POL-2001",
    plan: "premium",
    add_ons: [],
    purchased_on: "2026-04-22",
    sold_through: "Meridian Air checkout",
    trip: {
      destination: "Rome, Italy",
      departs_on: "2026-06-10",
      returns_on: "2026-06-18",
      trip_cost: 3100,
    },
    travelers: ["Maya Patel"],
    status: "active",
  },
  plan: {
    plan: "premium",
    name: "UnderCover Premium",
    trip_cancellation_max: 5000,
    trip_delay_waiting_hours: 6,
    trip_delay_max: 800,
    baggage_delay_waiting_hours: 12,
    baggage_delay_max: 300,
    baggage_max: 1500,
    per_item_limit: 300,
    passport_max: 250,
    emergency_medical_max: 100000,
    deductible: 50,
    deductible_applies_to: ["baggage", "emergency_medical"],
  },
  add_ons: [],
  customer: {
    customer_id: "CUS-3001",
    name: "Maya Patel",
    customer_since: "2023-04-11",
    previous_claims: [
      {
        claim_id: "CLM-0412",
        filed_on: "2024-08-19",
        incident_date: "2024-08-09",
        claim_type: "baggage_delay",
        summary: "Checked bag arrived 30 hours late in Lisbon",
        outcome: "approved",
        amount_paid: 140,
      },
    ],
  },
  decision: null,
  payment: null,
  steps: [],
};

export const handlers: Handler[] = [
  {
    handler_id: "HND-01",
    name: "Dana Whitfield",
    role: "Senior Claims Handler",
    can_approve_over_limit: true,
  },
  {
    handler_id: "HND-02",
    name: "Marcus Oyelaran",
    role: "Claims Handler",
    can_approve_over_limit: true,
  },
];

export function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

type Route = (init?: RequestInit) => Response;

export function stubFetch(routes: Partial<Record<string, Route>>) {
  const fetchMock = vi.fn((url: string, init?: RequestInit) => {
    const key = `${init?.method ?? "GET"} ${url}`;
    const route = routes[key] ?? routes[url];
    return Promise.resolve(
      route ? route(init) : json({ detail: "Not found" }, 404),
    );
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

export function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}
