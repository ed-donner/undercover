import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { ClaimDetail, ClaimSummary } from "./api";
import { App } from "./App";

const id = "CLM-1001";
const waiting: ClaimSummary = {
  claim_id: id,
  summary: "Flight canceled",
  amount_claimed_cents: 42000,
  status: "waiting",
  outcome: null,
};

const claim: ClaimDetail = {
  ...waiting,
  claim_type: "trip_delay",
  incident_date: "2026-06-18",
  submitted_on: "2026-06-24",
  incident_location: "Rome, Italy",
  story: "Our flight from Rome was canceled.",
  items: [{ description: "Hotel", category: "hotel", amount_cents: 42000 }],
  documents: [
    { name: "Carrier notice", type: "notice", content: "Departure canceled." },
  ],
  customer: {
    customer_id: "CUS-3001",
    name: "Maya Patel",
    email: "maya@example.test",
    phone: "555-0123",
    date_of_birth: "1990-01-01",
    customer_since: "2020-01-01",
    address: { street: "1 Main St", city: "Austin", state: "TX", zip: "78701" },
    previous_claims: [
      {
        claim_id: "CLM-001",
        claim_type: "baggage_delay",
        filed_on: "2025-05-22",
        incident_date: "2025-05-21",
        outcome: "approved",
        summary: "Baggage arrived a day late",
        amount_paid_cents: 4500,
      },
    ],
  },
  policy: {
    policy_id: "POL-2001",
    purchased_on: "2026-06-01",
    status: "active",
    sold_through: "Website",
    travelers: ["Maya Patel"],
    trip: {
      destination: "Rome, Italy",
      departs_on: "2026-06-10",
      returns_on: "2026-06-18",
      trip_cost_cents: 115000,
    },
  },
  plan: { name: "UnderCover Premium" },
  add_ons: [],
  decision: {
    outcome: "approve",
    payout_cents: 42000,
    reason: "The carrier confirmed the delay. Hotel costs are eligible.",
    policy_section: 3,
    policy_title: "Trip Delay",
    policy_wording_version: "2026.1",
    decided_at: "2026-06-24T11:30:00Z",
  },
  sign_off: null,
  payment: { amount_cents: 42000, paid_at: "2026-06-24T11:31:00Z" },
  activity: [
    {
      event_id: 1,
      thread_id: "run",
      event_type: "claim_read",
      occurred_at: "2026-06-24T11:29:00Z",
    },
  ],
};

function go(route: string) {
  window.history.replaceState(null, "", route);
  fireEvent(window, new Event("hashchange"));
}

afterEach(() => {
  cleanup();
  window.history.replaceState(null, "", "/");
  vi.unstubAllGlobals();
});

it("shows waiting, processing, sign-off and the actual completed outcomes", async () => {
  const rows = [
    waiting,
    { ...waiting, claim_id: "CLM-1002", status: "in_progress" },
    {
      ...waiting,
      claim_id: "CLM-1003",
      status: "waiting_for_sign_off",
      outcome: "approve",
    },
    ...["approve", "decline", "refer"].map((outcome, index) => ({
      ...waiting,
      claim_id: `CLM-${String(index + 1004)}`,
      status: "decided",
      outcome,
    })),
  ];
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json(rows)));
  render(<App />);
  const expected = [
    "Waiting",
    "In progress",
    "Waiting for sign-off",
    "Approved",
    "Declined",
    "Referred",
  ];
  for (const [index, label] of expected.entries()) {
    const row = await screen.findByRole("row", {
      name: new RegExp(`CLM-${String(1001 + index)}`),
    });
    expect(within(row).getByText(label)).toBeTruthy();
    expect(within(row).getByText("$420.00")).toBeTruthy();
    expect(within(row).queryByText("Decided")).toBeNull();
  }
});

it("shows loading and an empty queue", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json([])));
  render(<App />);
  expect(screen.getByRole("status").textContent).toBe("Loading claims…");
  expect(await screen.findByText("No claims in the queue.")).toBeTruthy();
});

it("shows API failures", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(new Response(null, { status: 503 })),
  );
  render(<App />);
  expect((await screen.findByRole("alert")).textContent).toContain(
    "backend returned 503",
  );
});

it("opens full evidence, the policy citation and the recorded activity", async () => {
  go("#/claims/CLM-1001");
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json(claim)));
  render(<App />);
  expect(
    await screen.findByRole("heading", { name: "Flight canceled" }),
  ).toBeTruthy();
  expect(screen.getByText("Section 3 · Trip Delay")).toBeTruthy();
  expect(
    screen.getByText(
      "The carrier confirmed the delay. Hotel costs are eligible.",
    ),
  ).toBeTruthy();
  expect(screen.getByText("Departure canceled.")).toBeTruthy();
  expect(screen.getByText("Baggage arrived a day late")).toBeTruthy();
  expect(screen.getByText("Simulated payment recorded · $420.00")).toBeTruthy();
  expect(
    screen.getByText("Read claim, policy and customer history"),
  ).toBeTruthy();
});

it("cancels a stale claim request on navigation to another claim", async () => {
  go("#/claims/CLM-1001");
  let oldSignal: AbortSignal | null | undefined;
  let finishOld = vi.fn<(response: Response) => void>();
  const fetch = vi.fn((path: string, request: RequestInit) => {
    if (path.endsWith(id)) {
      oldSignal = request.signal;
      return new Promise<Response>((resolve) => {
        finishOld = vi.fn(resolve);
      });
    }
    return Promise.resolve(
      Response.json({ ...claim, claim_id: "CLM-1002", summary: "Other claim" }),
    );
  });
  vi.stubGlobal("fetch", fetch);
  render(<App />);
  expect(screen.getByRole("status").textContent).toContain("CLM-1001");
  go("#/claims/CLM-1002");
  expect(
    await screen.findByRole("heading", { name: "Other claim" }),
  ).toBeTruthy();
  expect(oldSignal?.aborted).toBe(true);
  await act(async () => {
    finishOld(Response.json(claim));
    await Promise.resolve();
  });
  expect(screen.queryByRole("heading", { name: "Flight canceled" })).toBeNull();
});

it("shows the canonical instructions without editing controls", async () => {
  go("#/instructions");
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockResolvedValue(Response.json({ text: "Use the published policy." })),
  );
  render(<App />);
  expect(await screen.findByText("Use the published policy.")).toBeTruthy();
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(screen.queryByRole("button", { name: "Save" })).toBeNull();
});
