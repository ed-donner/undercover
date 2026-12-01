import { vi } from "vitest";
import type {
  Claim,
  ClaimSummary,
  Customer,
  Decision,
  Handler,
  Policy,
  Run,
  Step,
} from "./api";

type Routes = Record<string, unknown>;

/** Stub fetch with replies keyed by "METHOD /path". Unknown paths get a 404. */
export function mockApi(routes: Routes) {
  const fetchMock = vi.fn((input: string, init?: RequestInit) => {
    const key = `${init?.method ?? "GET"} ${input}`;
    const reply = routes[key];
    if (reply === undefined) {
      return Promise.resolve(
        Response.json({ detail: `No route ${key}` }, { status: 404 }),
      );
    }
    if (typeof reply === "function") {
      return Promise.resolve((reply as () => Response)());
    }
    return Promise.resolve(Response.json(reply));
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

export function refusal(detail: string) {
  return () => Response.json({ detail }, { status: 409 });
}

export const summary: ClaimSummary = {
  claim_id: "CLM-1001",
  customer_name: "Maya Patel",
  claim_type: "trip_delay",
  summary: "Flight home canceled by the airline",
  amount_claimed: 420,
  submitted_on: "2026-06-24",
  status: "waiting",
  decision: null,
  payout: null,
  paid: false,
  failures: 0,
};

export const claim: Claim = {
  claim_id: "CLM-1001",
  policy_id: "POL-2001",
  customer_id: "CUS-3001",
  claim_type: "trip_delay",
  submitted_on: "2026-06-24",
  incident_date: "2026-06-18",
  incident_location: "Rome, Italy",
  summary: "Flight home canceled by the airline",
  story: "My flight home from Rome on June 18 was canceled.",
  items: [
    {
      description: "Airport hotel, one night",
      category: "accommodation",
      goods_types: [],
      amount: 245,
    },
    {
      description: "Dinner and breakfast",
      category: "meals",
      goods_types: [],
      amount: 95,
    },
    {
      description: "Noise-canceling headphones",
      category: "electronics",
      goods_types: ["G-HEADPHONES"],
      amount: 80,
    },
  ],
  amount_claimed: 420,
  documents: [
    {
      name: "Hotel receipt",
      type: "receipt",
      content: "Hotel Aurelia Fiumicino. Total paid: $245.00.",
    },
  ],
  status: "waiting",
  failures: 0,
  sections_read: [],
  decision: null,
  payment: null,
  sign_off: null,
};

export const run: Run = {
  run_id: "run-1",
  cap: 5,
  status: "running",
  todos: [
    { task: "Decide CLM-1001", status: "done", claim_id: "CLM-1001" },
    { task: "Decide CLM-1004", status: "in_progress", claim_id: "CLM-1004" },
    { task: "Decide CLM-1007", status: "for_handler", claim_id: "CLM-1007" },
    { task: "Check for missed claims", status: "to_do", claim_id: null },
  ],
  summary: "",
  started_at: "2026-12-01T10:00:00+00:00",
  finished_at: null,
};

export const approval: Decision = {
  decision: "approve",
  payout: 420,
  calculation: "$245.00 + $95.00 + $80.00 = $420.00",
  reason: "The airline canceled the flight. The costs are covered.",
  policy_section: "Section 3, Trip Delay",
  decided_at: "2026-11-06T10:00:00+00:00",
};

export const decided: Claim = {
  ...claim,
  status: "decided",
  decision: approval,
  payment: { amount: 420, paid_at: "2026-11-06T10:00:01+00:00" },
};

export const held: Claim = {
  ...claim,
  amount_claimed: 3800,
  status: "awaiting_signoff",
  decision: {
    decision: "approve",
    payout: 2400,
    calculation: "Unrefunded costs $2,400.00",
    reason: "The trip was canceled for a covered reason.",
    policy_section: "Section 2, Trip Cancellation",
    decided_at: "2026-11-06T10:00:00+00:00",
  },
};

export const policy: Policy = {
  policy_id: "POL-2001",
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
  plan_details: {
    name: "UnderCover Premium",
    deductible: 50,
    deductible_applies_to: ["baggage", "emergency_medical"],
    trip_cancellation_max: 5000,
    trip_delay_waiting_hours: 6,
    trip_delay_max: 800,
    baggage_delay_waiting_hours: 12,
    baggage_delay_max: 300,
    baggage_max: 1500,
    per_item_limit: 300,
    passport_max: 250,
    emergency_medical_max: 100000,
  },
  add_on_details: [
    {
      add_on: "electronics_plus",
      name: "Electronics Plus",
      effect: "Raises the per-item limit for electronics.",
    },
  ],
};

export const customer: Customer = {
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

export function step(
  stepId: number,
  kind: Step["kind"],
  text: string,
  threadId = "t1",
): Step {
  return {
    step_id: stepId,
    thread_id: threadId,
    kind,
    text,
    recorded_at: "2026-11-06T10:00:00+00:00",
  };
}
