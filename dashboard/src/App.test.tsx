import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type {
  AgentInstructions,
  AgentRun,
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
    attempts: 0,
    failure_reason: null,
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
    attempts: 0,
    failure_reason: null,
    decision: "approve",
    payout: 3750,
    sign_off_required: true,
    signed_off: false,
    paid: false,
  },
  {
    claim_id: "CLM-1005",
    policy_id: "POL-2005",
    customer_id: "CUS-3005",
    claim_type: "passport",
    submitted_on: "2026-07-11",
    incident_date: "2026-07-04",
    incident_location: "Nairobi, Kenya",
    summary: "Passport eaten by a giraffe",
    amount_claimed: 243,
    status: "left_for_handler",
    attempts: 2,
    failure_reason: "Model timed out twice",
    decision: null,
    payout: null,
    sign_off_required: false,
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
    rationale:
      summary.decision === null ? null : "Covered emergency medical visit.",
    policy_section: summary.decision === null ? null : "Section 7",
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
      {
        id: 2,
        claim_id: summary.claim_id,
        step_type: "read",
        summary: "Read claims_manual section-7",
        detail: "7. Interpretation notes",
        created_at: "2026-07-06T00:00:01Z",
      },
    ],
  };
}

const INSTRUCTIONS: AgentInstructions = {
  queue_instructions: "Plan a to-do list and delegate claims.",
  claim_instructions: "Decide claims using the policy wording and manual.",
  model: "gemini-2.5-flash",
  payout_approval_limit: 1000,
};

const WORDING: PolicyWording = {
  version: "2026.1",
  content: "# Policy Wording\nAll amounts are in USD.",
};

const CURRENT_RUN: AgentRun = {
  run_id: "RUN-abc123",
  cap: 5,
  target_claim_id: "",
  status: "completed",
  summary: "Handled 3 claims.",
  started_at: "2026-07-06T00:00:00Z",
  finished_at: "2026-07-06T00:01:00Z",
  todos: [
    {
      id: 1,
      run_id: "RUN-abc123",
      position: 0,
      claim_id: "CLM-1001",
      title: "Work CLM-1001",
      status: "to_do",
      note: "",
    },
    {
      id: 2,
      run_id: "RUN-abc123",
      position: 1,
      claim_id: "CLM-1003",
      title: "Work CLM-1003",
      status: "done",
      note: "approve $3,750.00",
    },
    {
      id: 3,
      run_id: "RUN-abc123",
      position: 2,
      claim_id: "CLM-1005",
      title: "Work CLM-1005",
      status: "left_for_handler",
      note: "Model timed out twice",
    },
  ],
};

function urlFromInput(input: RequestInfo | URL): string {
  if (typeof input === "string") return input;
  if (input instanceof URL) return input.toString();
  return input.url;
}

function stubApiFetch(signedOffClaim = false, activeRun = false) {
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
    if (url === "/api/runs/current") {
      pollCount += 1;
      const run: AgentRun = {
        ...CURRENT_RUN,
        status: activeRun && pollCount === 1 ? "in_progress" : "completed",
      };
      return Promise.resolve(new Response(JSON.stringify({ run })));
    }
    if (url === "/api/claims") {
      const list = signedOffClaim
        ? CLAIMS.map((c) =>
            c.claim_id === "CLM-1003"
              ? { ...c, status: "decided", signed_off: true, paid: true }
              : c,
          )
        : CLAIMS;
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
    if (url === "/api/claims/CLM-1005") {
      return Promise.resolve(
        new Response(JSON.stringify(makeDetail(CLAIMS[2]))),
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
  it("renders queue, to-do list, sections read, and left-for-handler claims", async () => {
    stubApiFetch();
    render(<App />);

    expect(await screen.findByText("Backend: up")).toBeDefined();
    expect(await screen.findByText("Claims queue (3)")).toBeDefined();
    expect(await screen.findByText("Started CLM-1001")).toBeDefined();
    expect(await screen.findByText("Sections read (1)")).toBeDefined();
    expect(
      screen.getByText(
        "Read claims_manual section-7 — 7. Interpretation notes",
      ),
    ).toBeDefined();
    expect(screen.getByText("Handled 3 claims.")).toBeDefined();

    fireEvent.click(screen.getByRole("button", { name: "Left for handler" }));
    expect(screen.getByText("Claims queue (1)")).toBeDefined();

    fireEvent.click(
      within(screen.getByRole("region", { name: "Claims queue" })).getByRole(
        "button",
        { name: /CLM-1005/i },
      ),
    );
    expect(
      await screen.findByText(/Handler note: Model timed out twice/),
    ).toBeDefined();
  });

  it("allows handler sign-off and payment on high-value claims", async () => {
    const fetchMock = stubApiFetch();
    render(<App />);

    await screen.findByText("Claims queue (3)");
    fireEvent.click(
      within(
        screen.getByRole("region", { name: "Queue agent to-do list" }),
      ).getByRole("button", { name: "CLM-1003" }),
    );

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

  it("polls for updates while a queue run is in progress", async () => {
    const fetchMock = stubApiFetch(false, true);
    render(<App />);

    expect(await screen.findByText("Started CLM-1001")).toBeDefined();
    await waitFor(
      () => {
        const runCalls = fetchMock.mock.calls.filter(
          (call) => urlFromInput(call[0]) === "/api/runs/current",
        );
        expect(runCalls.length).toBeGreaterThanOrEqual(2);
      },
      { timeout: 4000 },
    );
  });

  it("shows both read-only instructions and toggles dark mode", async () => {
    stubApiFetch();
    render(<App />);

    await screen.findByText("Backend: up");
    fireEvent.click(screen.getByRole("button", { name: "Agent instructions" }));
    expect(
      await screen.findByText("Plan a to-do list and delegate claims."),
    ).toBeDefined();
    expect(
      screen.getByText("Decide claims using the policy wording and manual."),
    ).toBeDefined();
    expect(screen.getByText("gemini-2.5-flash")).toBeDefined();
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
