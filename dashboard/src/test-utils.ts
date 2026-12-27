import { vi } from "vitest";
import type {
  Claim,
  ClaimHistory,
  ClaimSummary,
  Handler,
  Policy,
  Step,
} from "./api";

export const QUEUE: ClaimSummary[] = [
  {
    claim_id: "CLM-1001",
    customer_id: "CUS-3001",
    customer_name: "Maya Patel",
    claim_type: "trip_delay",
    summary: "Flight home canceled",
    submitted_on: "2026-06-24",
    amount_claimed: 420,
    status: "waiting",
    failures: 0,
    decision: null,
    payout: null,
  },
  {
    claim_id: "CLM-1002",
    customer_id: "CUS-3002",
    customer_name: "Tom Okafor",
    claim_type: "baggage",
    summary: "Suitcase lost",
    submitted_on: "2026-07-20",
    amount_claimed: 1150,
    status: "waiting_for_sign_off",
    failures: 0,
    decision: "approve",
    payout: 1150,
  },
  {
    claim_id: "CLM-1003",
    customer_id: "CUS-3003",
    customer_name: "Lena Brandt",
    claim_type: "emergency_medical",
    summary: "Clinic visit",
    submitted_on: "2026-07-06",
    amount_claimed: 3800,
    status: "decided",
    failures: 0,
    decision: "decline",
    payout: 0,
  },
  {
    claim_id: "CLM-1004",
    customer_id: "CUS-3004",
    customer_name: "Sam Reyes",
    claim_type: "baggage_delay",
    summary: "Bag arrived late",
    submitted_on: "2026-07-10",
    amount_claimed: 186,
    status: "in_progress",
    failures: 0,
    decision: null,
    payout: null,
  },
  {
    claim_id: "CLM-1005",
    customer_id: "CUS-3005",
    customer_name: "Ana Lima",
    claim_type: "passport",
    summary: "Passport lost",
    submitted_on: "2026-07-14",
    amount_claimed: 243,
    status: "left_for_handler",
    failures: 2,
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

export const CLAIM: Claim = {
  claim_id: "CLM-1001",
  policy_id: "POL-2001",
  customer_id: "CUS-3001",
  claim_type: "trip_delay",
  submitted_on: "2026-06-24",
  incident_date: "2026-06-18",
  incident_location: "Rome, Italy",
  summary: "Flight home canceled",
  story: "My flight home from Rome was canceled by the airline.",
  items: [
    {
      description: "Airport hotel, one night",
      category: "accommodation",
      amount: 245,
    },
    { description: "Dinner and breakfast", category: "meals", amount: 95 },
  ],
  amount_claimed: 340,
  failures: 0,
  documents: [
    {
      name: "Hotel receipt",
      type: "receipt",
      content: "One night, June 18 to June 19, 2026. Total paid: $245.00.",
    },
  ],
  status: "decided",
  decision: {
    decision: "approve",
    payout: 340,
    reason: "The crew problem delayed the flight past the waiting period.",
    policy_section: "Section 3, Trip Delay",
    decided_at: "2026-12-20T10:00:00+00:00",
  },
  sign_off: null,
  payment: { amount: 340, paid_at: "2026-12-20T10:00:05+00:00" },
  reads: [
    {
      read_id: 1,
      document: "policy_wording",
      section: 3,
      title: "Trip Delay",
      read_at: "2026-12-20T10:00:02+00:00",
    },
    {
      read_id: 2,
      document: "claims_manual",
      section: 10,
      title: "Meals without receipts",
      read_at: "2026-12-20T10:00:03+00:00",
    },
  ],
};

export const POLICY: Policy = {
  policy_id: "POL-2001",
  customer_id: "CUS-3001",
  plan: "premium",
  add_ons: ["electronics_plus"],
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
};

export const HISTORY: ClaimHistory = {
  customer_id: "CUS-3001",
  name: "Maya Patel",
  previous_claims: [
    {
      claim_id: "CLM-0412",
      filed_on: "2024-08-19",
      incident_date: "2024-08-09",
      claim_type: "baggage_delay",
      summary: "Checked bag arrived 30 hours late",
      outcome: "approved",
      amount_paid: 140,
    },
  ],
};

export const STEPS: Step[] = [
  {
    step_id: 1,
    kind: "tool_call",
    text: 'get_claim(claim_id="CLM-1001")',
    created_at: "2026-12-20T10:00:00+00:00",
  },
  {
    step_id: 2,
    kind: "tool_result",
    text: 'get_claim: {"claim_id":"CLM-1001"}',
    created_at: "2026-12-20T10:00:01+00:00",
  },
  {
    step_id: 3,
    kind: "message",
    text: "Approved and paid $340.00.",
    created_at: "2026-12-20T10:00:06+00:00",
  },
];

export const HANDLERS: Handler[] = [
  {
    handler_id: "HND-01",
    name: "Dana Whitfield",
    role: "Senior Claims Handler",
    email: "dana.whitfield@undercover.example",
    can_approve_over_limit: true,
  },
  {
    handler_id: "HND-03",
    name: "Priya Raman",
    role: "Claims Handler",
    email: "priya.raman@undercover.example",
    can_approve_over_limit: false,
  },
];

/** The API's answers for one claim's page. */
export function claimRoutes(claim: Claim): Record<string, unknown> {
  return {
    [`GET /api/claims/${claim.claim_id}`]: claim,
    [`GET /api/claims/${claim.claim_id}/steps`]: STEPS,
    "GET /api/policies/POL-2001": POLICY,
    "GET /api/customers/CUS-3001/history": HISTORY,
    "GET /api/handlers": HANDLERS,
  };
}
