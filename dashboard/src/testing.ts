import { vi } from "vitest";
import type { Claim, ClaimSummary, Customer, Handler, Policy } from "./types";

/** Stub fetch with fixed responses, keyed by URL, or "POST url" for a POST. */
export function stubApi(routes: Record<string, unknown>) {
  const fetchMock = vi.fn((url: string, init?: RequestInit) => {
    const body = routes[init?.method === "POST" ? `POST ${url}` : url];
    return Promise.resolve(
      body === undefined
        ? new Response("Not found", { status: 404 })
        : Response.json(body),
    );
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

export const SUMMARIES: ClaimSummary[] = [
  {
    claim_id: "CLM-1001",
    summary: "Flight home canceled by the airline",
    claim_type: "trip_delay",
    submitted_on: "2026-06-24",
    amount_claimed: 420,
    state: "decided",
    decision: "approve",
    payout: 420,
  },
  {
    claim_id: "CLM-1002",
    summary: "Suitcase lost on a connection",
    claim_type: "baggage",
    submitted_on: "2026-07-20",
    amount_claimed: 1150,
    state: "waiting",
    decision: null,
    payout: null,
  },
  {
    claim_id: "CLM-1008",
    summary: "Trip canceled after a broken leg",
    claim_type: "trip_cancellation",
    submitted_on: "2026-06-29",
    amount_claimed: 2440,
    state: "waiting_for_sign_off",
    decision: "approve",
    payout: 1250,
  },
  {
    claim_id: "CLM-1010",
    summary: "Clinic visit abroad",
    claim_type: "emergency_medical",
    submitted_on: "2026-07-02",
    amount_claimed: 1350,
    state: "decided",
    decision: "decline",
    payout: 0,
  },
];

export const CLAIM: Claim = {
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
    {
      description: "Airport hotel, one night",
      category: "accommodation",
      amount: 245,
    },
    { description: "Dinner and breakfast", category: "meals", amount: 175 },
  ],
  amount_claimed: 420,
  documents: [
    {
      name: "Hotel receipt",
      type: "receipt",
      content: "Hotel Aurelia Fiumicino. Total paid: $245.00.",
    },
  ],
  state: "decided",
  decision: {
    decision: "approve",
    payout: 420,
    reasons: "The crew problem delayed the flight for more than six hours.",
    policy_section: "3. Trip Delay",
    decided_at: "2026-12-13T10:00:00+00:00",
  },
  sign_off: null,
  payment: { amount: 420, paid_at: "2026-12-13T10:00:05+00:00" },
};

export const WAITING_CLAIM: Claim = {
  ...CLAIM,
  claim_id: "CLM-1008",
  state: "waiting_for_sign_off",
  decision: {
    decision: "approve",
    payout: 1250,
    reasons: "The trip was canceled for a covered reason.",
    policy_section: "2. Trip Cancellation and Interruption",
    decided_at: "2026-12-13T10:00:00+00:00",
  },
  payment: null,
};

export const POLICY: Policy = {
  policy_id: "POL-2001",
  purchased_on: "2026-04-22",
  sold_through: "Meridian Air checkout",
  trip: {
    destination: "Rome, Italy",
    departs_on: "2026-06-10",
    returns_on: "2026-06-18",
    trip_cost: 3100,
  },
  travelers: ["Maya Patel"],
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
  },
  add_ons: [],
};

export const CUSTOMER: Customer = {
  customer_id: "CUS-3001",
  name: "Maya Patel",
  email: "maya.patel@example.com",
  phone: "+1 201 555 0143",
  customer_since: "2023-04-11",
  previous_claims: [
    {
      claim_id: "CLM-0412",
      filed_on: "2024-08-19",
      claim_type: "baggage_delay",
      summary: "Checked bag arrived 30 hours late in Lisbon",
      outcome: "approved",
      amount_paid: 140,
    },
  ],
};

export const HANDLERS: Handler[] = [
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

export function claimRoutes(claim: Claim, extra: Record<string, unknown> = {}) {
  const url = `/api/claims/${claim.claim_id}`;
  return {
    [url]: claim,
    [`${url}/policy`]: POLICY,
    [`${url}/customer`]: CUSTOMER,
    [`${url}/steps`]: [],
    "/api/handlers": HANDLERS,
    ...extra,
  };
}
