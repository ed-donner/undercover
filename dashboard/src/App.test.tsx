import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type {
  AgentInstructions,
  ClaimDetail,
  ClaimSummary,
  HandlerRecord,
  PolicyWording,
} from "./api";
import { App } from "./App";

const HANDLERS: HandlerRecord[] = [
  {
    handler_id: "HND-01",
    name: "Dana Whitfield",
    role: "Senior Claims Handler",
    email: "dana@undercover.example",
    can_approve_over_limit: true,
  },
];

const CLAIMS: ClaimSummary[] = [
  {
    claim_id: "CLM-1001",
    policy_id: "POL-2001",
    customer_id: "CUS-3001",
    claim_type: "trip_delay",
    submitted_on: "2026-06-24",
    incident_date: "2026-06-18",
    incident_location: "Rome, Italy",
    summary: "Flight home canceled by the airline",
    amount_claimed: 420,
    status: "waiting",
    decision: null,
    payout: null,
    sign_off_required: false,
    signed_off: false,
    paid: false,
  },
  {
    claim_id: "CLM-1003",
    policy_id: "POL-2003",
    customer_id: "CUS-3003",
    claim_type: "emergency_medical",
    submitted_on: "2026-07-06",
    incident_date: "2026-06-27",
    incident_location: "Lisbon, Portugal",
    summary: "Hospital visit abroad after a fall",
    amount_claimed: 3800,
    status: "waiting_for_sign_off",
    decision: "approve",
    payout: 3750,
    sign_off_required: true,
    signed_off: false,
    paid: false,
  },
];

function makeDetail(summary: ClaimSummary, signedOff = false): ClaimDetail {
  return {
    ...summary,
    status: signedOff ? "decided" : summary.status,
    signed_off: signedOff,
    paid: signedOff,
    story: "Customer story details.",
    items: [{ description: "Expense", category: "medical", amount: 3800 }],
    documents: [
      { name: "Hospital bill", type: "invoice", content: "Paid $3,800.00" },
    ],
    rationale: "Covered emergency medical visit.",
    policy_section: "Section 7",
    signed_off_by: signedOff ? "HND-01" : null,
    signed_off_at: null,
    paid_amount: signedOff ? summary.payout : null,
    paid_at: null,
    decided_at: null,
    policy: {
      policy_id: summary.policy_id,
      customer_id: summary.customer_id,
      plan: "premium",
      plan_details: {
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
      purchased_on: "2026-05-04",
      sold_through: "TripNest",
      trip: {
        destination: "Lisbon, Portugal",
        departs_on: "2026-06-22",
        returns_on: "2026-07-01",
        trip_cost: 2900,
      },
      travelers: ["Aiko Tanaka"],
      status: "active",
    },
    customer: {
      customer_id: summary.customer_id,
      name: "Aiko Tanaka",
      email: "aiko@example.com",
      phone: "+1 555 0100",
      date_of_birth: "1992-01-01",
      address: {
        street: "1 Main St",
        city: "Seattle",
        state: "WA",
        zip: "98101",
      },
      customer_since: "2024-01-01",
      previous_claims: [
        {
          claim_id: "CLM-0100",
          filed_on: "2025-01-05",
          incident_date: "2025-01-01",
          claim_type: "baggage",
          summary: "Lost charger",
          outcome: "approved",
          amount_paid: 40,
        },
      ],
    },
    steps: [
      {
        id: 1,
        claim_id: summary.claim_id,
        step_type: "start",
        summary: `Started ${summary.claim_id}`,
        detail: "Thread t1",
        created_at: "2026-07-06T00:00:00Z",
      },
    ],
  };
}

const INSTRUCTIONS: AgentInstructions = {
  instructions: "Decide claims using the policy wording.",
  model: "openai/gpt-6-luna",
  payout_approval_limit: 1000,
};

const WORDING: PolicyWording = {
  version: "2026.1",
  content: "# Policy Wording\nAll amounts are in USD.",
};

function urlFromInput(input: RequestInfo | URL): string {
  if (typeof input === "string") return input;
  if (input instanceof URL) return input.toString();
  return input.url;
}

function stubApiFetch(signedOffClaim = false, inProgressFirst = false) {
  let pollCount = 0;
  const fetchMock = vi.fn((input: RequestInfo | URL) => {
    const url = urlFromInput(input);
    if (url === "/api/health") {
      return Promise.resolve(new Response(JSON.stringify({ status: "ok" })));
    }
    if (url === "/api/handlers") {
      return Promise.resolve(new Response(JSON.stringify(HANDLERS)));
    }
    if (url === "/api/agent/instructions") {
      return Promise.resolve(new Response(JSON.stringify(INSTRUCTIONS)));
    }
    if (url === "/api/policy-wording") {
      return Promise.resolve(new Response(JSON.stringify(WORDING)));
    }
    if (url === "/api/claims") {
      pollCount += 1;
      const firstStatus =
        inProgressFirst && pollCount === 1 ? "in_progress" : CLAIMS[0].status;
      const list = [
        { ...CLAIMS[0], status: firstStatus },
        signedOffClaim
          ? { ...CLAIMS[1], status: "decided", signed_off: true, paid: true }
          : CLAIMS[1],
      ];
      return Promise.resolve(new Response(JSON.stringify(list)));
    }
    if (url === "/api/claims/CLM-1001") {
      return Promise.resolve(
        new Response(JSON.stringify(makeDetail(CLAIMS[0]))),
      );
    }
    if (url === "/api/claims/CLM-1003") {
      return Promise.resolve(
        new Response(JSON.stringify(makeDetail(CLAIMS[1], signedOffClaim))),
      );
    }
    if (url.endsWith("/sign-off") || url.endsWith("/pay")) {
      return Promise.resolve(
        new Response(JSON.stringify(makeDetail(CLAIMS[1], true))),
      );
    }
    return Promise.resolve(new Response("Not found", { status: 404 }));
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("App", () => {
  it("renders queue, filters claims, and loads details", async () => {
    stubApiFetch();
    render(<App />);

    expect(await screen.findByText("Backend: up")).toBeDefined();
    expect(await screen.findByText("Claims queue (2)")).toBeDefined();
    expect(await screen.findByText("Started CLM-1001")).toBeDefined();

    fireEvent.click(
      screen.getByRole("button", { name: "Waiting for sign-off" }),
    );
    expect(screen.getByText("Claims queue (1)")).toBeDefined();

    fireEvent.click(screen.getByRole("button", { name: /CLM-1003/i }));
    expect(await screen.findByText("Blocked pending sign-off")).toBeDefined();
    expect(screen.getByText("$3,750.00")).toBeDefined();
  });

  it("allows handler sign-off and payment on high-value claims", async () => {
    const fetchMock = stubApiFetch();
    render(<App />);

    await screen.findByText("Claims queue (2)");
    fireEvent.click(screen.getByRole("button", { name: /CLM-1003/i }));

    const signOffBtn = await screen.findByRole("button", {
      name: "Sign off and pay",
    });
    fireEvent.click(signOffBtn);

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/claims/CLM-1003/sign-off",
        expect.objectContaining({ method: "POST" }),
      );
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/claims/CLM-1003/pay",
        expect.objectContaining({ method: "POST" }),
      );
    });
    expect(await screen.findByText("Paid")).toBeDefined();
  });

  it("polls for updates while a claim is in progress", async () => {
    const fetchMock = stubApiFetch(false, true);
    vi.spyOn(window, "setInterval");
    render(<App />);

    expect(await screen.findByText("Started CLM-1001")).toBeDefined();
    await waitFor(
      () => {
        const claimsCalls = fetchMock.mock.calls.filter(
          (call) => urlFromInput(call[0]) === "/api/claims",
        );
        expect(claimsCalls.length).toBeGreaterThanOrEqual(2);
      },
      { timeout: 4000 },
    );
  });

  it("shows read-only agent instructions and toggles dark mode", async () => {
    stubApiFetch();
    render(<App />);

    await screen.findByText("Backend: up");
    fireEvent.click(screen.getByRole("button", { name: "Agent instructions" }));
    expect(
      await screen.findByText("Decide claims using the policy wording."),
    ).toBeDefined();
    expect(screen.getByText(/Policy wording \(v2026\.1\)/)).toBeDefined();

    fireEvent.click(screen.getByRole("button", { name: "Dark mode" }));
    expect(document.documentElement.dataset.theme).toBe("dark");
  });

  it("shows backend down and error alert when API fails", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
    render(<App />);

    expect(await screen.findByText("Backend: down")).toBeDefined();
    expect(await screen.findByRole("alert")).toBeDefined();
  });
});
