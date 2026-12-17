import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, expect, it, vi } from "vitest";
import type { Claim, ClaimHistory, Handler, Policy, Step } from "./api";
import { App } from "./App";
import { stubApi } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const CLAIM: Claim = {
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
    { description: "Taxis", category: "transport", amount: 175 },
  ],
  amount_claimed: 420,
  documents: [
    {
      name: "Hotel receipt",
      type: "receipt",
      content: "One night. Total paid: $245.00.",
    },
  ],
  status: "waiting",
  decision: null,
  sign_off: null,
  payment: null,
};

const POLICY: Policy = {
  policy_id: "POL-2001",
  plan: "premium",
  add_ons: ["electronics_plus"],
  purchased_on: "2026-04-22",
  trip: {
    destination: "Rome, Italy",
    departs_on: "2026-06-10",
    returns_on: "2026-06-18",
    trip_cost: 3100,
  },
  travelers: ["Maya Patel"],
  plan_details: { name: "UnderCover Premium" },
  add_on_details: [{ add_on: "electronics_plus", name: "Electronics Plus" }],
};

const HISTORY: ClaimHistory = {
  customer_id: "CUS-3001",
  name: "Maya Patel",
  customer_since: "2023-04-11",
  previous_claims: [
    {
      claim_id: "CLM-0412",
      filed_on: "2024-08-19",
      incident_date: "2024-08-09",
      claim_type: "baggage_delay",
      summary: "Bag arrived late",
      outcome: "approved",
      amount_paid: 140,
    },
  ],
};

const HANDLERS: Handler[] = [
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

const DECISION = {
  reason: "The airline canceled the flight for a crew problem.",
  policy_section: "3. Trip Delay",
  decided_at: "2026-12-17T22:15:24+00:00",
};

function step(step_id: number, overrides: Partial<Step>): Step {
  return {
    step_id,
    thread_id: "thread-1",
    kind: "tool_call",
    name: "get_claim",
    content: "{}",
    created_at: "2026-12-17T22:15:20+00:00",
    ...overrides,
  };
}

function api(claim: Claim, steps: Step[] = []) {
  const gets: Record<string, unknown> = {
    "/api/claims/CLM-1001": claim,
    "/api/claims/CLM-1001/steps": steps,
    "/api/policies/POL-2001": POLICY,
    "/api/customers/CUS-3001/history": HISTORY,
    "/api/handlers": HANDLERS,
  };
  return { gets, fetch: stubApi(gets) };
}

function renderClaim() {
  render(
    <MemoryRouter initialEntries={["/claims/CLM-1001"]}>
      <App />
    </MemoryRouter>,
  );
}

it("shows the claim in full", async () => {
  api(CLAIM);
  renderClaim();
  expect(
    await screen.findByRole("heading", { name: "CLM-1001" }),
  ).toBeDefined();
  expect(
    screen.getByText("My flight home from Rome was canceled."),
  ).toBeDefined();
  expect(screen.getByText("Airport hotel")).toBeDefined();
  expect(screen.getByText("$420.00")).toBeDefined();
  expect(screen.getByText("One night. Total paid: $245.00.")).toBeDefined();
  expect(
    screen.getByText("The agent hasn't worked this claim yet."),
  ).toBeDefined();
  expect(screen.getByText("No steps yet.")).toBeDefined();
});

it("shows the policy and the claim history", async () => {
  api(CLAIM);
  renderClaim();
  expect(await screen.findByText("UnderCover Premium")).toBeDefined();
  expect(screen.getByText("Electronics Plus")).toBeDefined();
  expect(screen.getByText("$3,100.00")).toBeDefined();
  expect(screen.getByText("CLM-0412")).toBeDefined();
  expect(screen.getByText("Approved, $140.00 paid")).toBeDefined();
});

it("says when a customer has no earlier claims", async () => {
  const { gets } = api(CLAIM);
  gets["/api/customers/CUS-3001/history"] = {
    ...HISTORY,
    previous_claims: [],
  };
  renderClaim();
  expect(await screen.findByText("No earlier claims.")).toBeDefined();
});

it("shows an approval that has been paid", async () => {
  api({
    ...CLAIM,
    status: "decided",
    decision: { ...DECISION, decision: "approve", payout: 420 },
    payment: { amount: 420, paid_at: "2026-12-17T22:15:25+00:00" },
  });
  renderClaim();
  const panel = await screen.findByRole("region", {
    name: "The agent's decision",
  });
  expect(within(panel).getByText("Approved")).toBeDefined();
  expect(within(panel).getByText(DECISION.reason)).toBeDefined();
  expect(
    within(panel).getByText("Policy section: 3. Trip Delay"),
  ).toBeDefined();
  expect(within(panel).getByText(/^Paid/)).toBeDefined();
});

it("shows an approval not paid yet", async () => {
  api({
    ...CLAIM,
    status: "in_progress",
    decision: { ...DECISION, decision: "approve", payout: 420 },
  });
  renderClaim();
  expect(await screen.findByText("Not paid yet.")).toBeDefined();
});

it("shows a decline and a referral without a payment", async () => {
  const { gets } = api({
    ...CLAIM,
    status: "decided",
    decision: { ...DECISION, decision: "decline", payout: 0 },
  });
  renderClaim();
  expect(await screen.findByText("Declined")).toBeDefined();
  expect(screen.queryByText(/paid yet/)).toBeNull();
  cleanup();
  gets["/api/claims/CLM-1001"] = {
    ...CLAIM,
    status: "decided",
    decision: { ...DECISION, decision: "refer", payout: 0 },
  };
  renderClaim();
  expect(await screen.findByText("Referred")).toBeDefined();
});

it("says when the agent is working", async () => {
  api({ ...CLAIM, status: "in_progress" }, [
    step(1, { kind: "start", name: "start_claim" }),
  ]);
  renderClaim();
  expect(
    await screen.findByText("The agent is working on this claim."),
  ).toBeDefined();
  expect(screen.getByText("Started work")).toBeDefined();
});

it("shows the agent's steps in order", async () => {
  api({ ...CLAIM, status: "in_progress" }, [
    step(1, { kind: "start", name: "start_claim" }),
    step(2, { kind: "tool_call", name: "get_claim" }),
    step(3, { kind: "tool_result", name: "get_claim", content: '{"a":1}' }),
    step(4, {
      kind: "tool_result",
      name: "pay_claim",
      content: "Refused: A payout over $1,000.00 needs a handler's sign-off.",
    }),
    step(5, { kind: "reply", name: "agent", content: "Approved." }),
  ]);
  renderClaim();
  const steps = await screen.findByRole("list", { name: "Steps" });
  const titles = within(steps)
    .getAllByRole("listitem")
    .map((item) => item.querySelector(".step-title")?.textContent);
  expect(titles).toEqual([
    "Started work",
    "Reading the claim",
    "Read the claim",
    "Payment refused",
    "The agent says",
  ]);
  expect(within(steps).getByText("Approved.")).toBeDefined();
});

it("lets a handler sign off and pay", async () => {
  const awaiting: Claim = {
    ...CLAIM,
    status: "awaiting_sign_off",
    decision: { ...DECISION, decision: "approve", payout: 1250 },
  };
  const gets: Record<string, unknown> = {
    "/api/claims/CLM-1001": awaiting,
    "/api/claims/CLM-1001/steps": [],
    "/api/handlers": HANDLERS,
  };
  const signedOff = vi.fn((body: unknown) => {
    const paid: Claim = {
      ...awaiting,
      status: "decided",
      sign_off: {
        handler_id: "HND-02",
        handler_name: "Marcus Oyelaran",
        signed_off_at: "2026-12-17T22:20:00+00:00",
      },
      payment: { amount: 1250, paid_at: "2026-12-17T22:20:00+00:00" },
    };
    gets["/api/claims/CLM-1001"] = paid;
    return { body, paid };
  });
  stubApi(gets, { "/api/claims/CLM-1001/sign-off": signedOff });
  renderClaim();
  expect(await screen.findByText(/Payment waiting for sign-off/)).toBeDefined();
  const handler = await screen.findByRole("option", {
    name: "Marcus Oyelaran",
  });
  fireEvent.change(screen.getByLabelText("Handler"), {
    target: { value: handler.getAttribute("value") },
  });
  fireEvent.click(
    screen.getByRole("button", { name: "Sign off and pay $1,250.00" }),
  );
  expect(
    await screen.findByText(/signed off by Marcus Oyelaran/),
  ).toBeDefined();
  expect(signedOff).toHaveBeenCalledWith({ handler_id: "HND-02" });
});

it("shows why a sign-off failed", async () => {
  const awaiting: Claim = {
    ...CLAIM,
    status: "awaiting_sign_off",
    decision: { ...DECISION, decision: "approve", payout: 1250 },
  };
  stubApi({
    "/api/claims/CLM-1001": awaiting,
    "/api/claims/CLM-1001/steps": [],
    "/api/handlers": HANDLERS,
  });
  renderClaim();
  await screen.findByRole("option", { name: "Dana Whitfield" });
  fireEvent.click(screen.getByRole("button", { name: /Sign off and pay/ }));
  expect(await screen.findByText(/sign-off not found/)).toBeDefined();
});

it("says when the claim can't be loaded", async () => {
  stubApi({});
  renderClaim();
  expect(
    await screen.findByText(/\/api\/claims\/CLM-1001 not found/),
  ).toBeDefined();
});
