import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { Claim, Step } from "./api";
import { ClaimPage } from "./ClaimPage";
import { claim, mockApi } from "./test-utils";

const POLICY = {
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

const HISTORY = {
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

const HANDLERS = [
  {
    handler_id: "HND-01",
    name: "Dana Whitfield",
    role: "Senior Claims Handler",
    can_approve_over_limit: true,
  },
];

const step = (overrides: Partial<Step>): Step => ({
  step_id: 1,
  claim_id: "CLM-1001",
  thread_id: "thread-1",
  kind: "tool_call",
  title: "get_claim",
  detail: '{"claim_id": "CLM-1001"}',
  created_at: "2026-06-24T10:15:00+00:00",
  ...overrides,
});

function showClaim(current: () => Claim, steps: Step[] = []) {
  return mockApi({
    "GET /api/claims/CLM-1001": () => Response.json(current()),
    "GET /api/claims/CLM-1001/steps": steps,
    "GET /api/policies/POL-2001": POLICY,
    "GET /api/customers/CUS-3001/claim-history": HISTORY,
    "GET /api/handlers": HANDLERS,
  });
}

const signOffWaiting = claim({
  status: "waiting_for_sign_off",
  decision: "approve",
  payout: 1500,
  reason: "Covered under the plan.",
  policy_section: "Section 5, Baggage and Personal Effects",
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows the claim in full, with its policy and history", async () => {
  showClaim(() => claim({}));
  render(<ClaimPage claimId="CLM-1001" />);
  expect(
    await screen.findByText("My flight home from Rome was canceled."),
  ).toBeDefined();
  expect(screen.getByText("Waiting")).toBeDefined();
  expect(screen.getByText("Jun 18, 2026, Rome, Italy")).toBeDefined();
  const items = screen.getAllByRole("table")[0];
  expect(within(items).getAllByRole("row")).toHaveLength(5);
  expect(within(items).getByText("$420.00")).toBeDefined();
  expect(screen.getByText("Meridian Air cancellation notice")).toBeDefined();
  expect(await screen.findByText("Premium")).toBeDefined();
  expect(screen.getByText("Electronics plus")).toBeDefined();
  expect(screen.getByText("$3,100.00")).toBeDefined();
  expect(await screen.findByText("CLM-0412")).toBeDefined();
  expect(
    screen.getByText("The agent hasn't decided this claim yet."),
  ).toBeDefined();
  expect(
    await screen.findByText("The agent hasn't worked this claim yet."),
  ).toBeDefined();
});

it("shows a paid approval with its reason", async () => {
  showClaim(() =>
    claim({
      status: "decided",
      decision: "approve",
      payout: 420,
      reason: "The delay was covered.",
      policy_section: "Section 3, Trip Delay",
      paid_amount: 420,
      paid_at: "2026-06-24T10:16:00+00:00",
    }),
  );
  render(<ClaimPage claimId="CLM-1001" />);
  expect(await screen.findByText("Approved")).toBeDefined();
  expect(screen.getByText("The delay was covered.")).toBeDefined();
  expect(screen.getByText("Section 3, Trip Delay")).toBeDefined();
  expect(screen.getByText(/^Paid/).textContent).toMatch(/^Paid \$420\.00 on/);
});

it("shows an approval that hasn't been paid yet", async () => {
  showClaim(() => claim({ status: "decided", decision: "approve", payout: 9 }));
  render(<ClaimPage claimId="CLM-1001" />);
  expect(await screen.findByText("Not paid yet.")).toBeDefined();
});

it("signs off a payout over the limit, which pays it", async () => {
  let current = signOffWaiting;
  const fetchMock = showClaim(() => current);
  render(<ClaimPage claimId="CLM-1001" />);
  expect(await screen.findByText(/The payment is blocked/)).toBeDefined();

  const button = screen.getByRole("button", { name: "Sign off and pay" });
  expect((button as HTMLButtonElement).disabled).toBe(true);
  await screen.findByRole("option", { name: "Dana Whitfield" });
  fireEvent.change(screen.getByLabelText("Handler"), {
    target: { value: "HND-01" },
  });
  current = {
    ...signOffWaiting,
    status: "decided",
    signed_off_by: "HND-01",
    signed_off_at: "2026-06-24T11:00:00+00:00",
    paid_amount: 1500,
    paid_at: "2026-06-24T11:00:00+00:00",
  };
  fetchMock.mockImplementationOnce(() =>
    Promise.resolve(Response.json(current)),
  );
  fireEvent.click(button);

  expect(await screen.findByText(/Signed off by Dana Whitfield/)).toBeDefined();
  expect(screen.getByText(/^Paid/).textContent).toMatch(/^Paid \$1,500\.00 on/);
  const [url, init] = fetchMock.mock.calls.find(
    ([, options]) => options?.method === "POST",
  ) as [string, RequestInit];
  expect(url).toBe("/api/claims/CLM-1001/sign-off");
  expect(init.body).toBe(JSON.stringify({ handler_id: "HND-01" }));
});

it("shows a sign-off the backend refuses", async () => {
  const fetchMock = showClaim(() => signOffWaiting);
  render(<ClaimPage claimId="CLM-1001" />);
  await screen.findByRole("option", { name: "Dana Whitfield" });
  fireEvent.change(screen.getByLabelText("Handler"), {
    target: { value: "HND-01" },
  });
  fetchMock.mockImplementationOnce(() =>
    Promise.resolve(
      Response.json(
        { detail: "Claim CLM-1001 isn't waiting for sign-off" },
        { status: 409 },
      ),
    ),
  );
  fireEvent.click(screen.getByRole("button", { name: "Sign off and pay" }));
  expect((await screen.findByRole("alert")).textContent).toBe(
    "Claim CLM-1001 isn't waiting for sign-off",
  );
});

it("shows the agent's steps in order", async () => {
  showClaim(
    () => claim({ status: "in_progress" }),
    [
      step({ step_id: 1, kind: "message", title: "Agent", detail: "Reading." }),
      step({ step_id: 2 }),
      step({ step_id: 3, kind: "tool_result", detail: '{"claim_id": 1}' }),
      step({
        step_id: 4,
        kind: "tool_result",
        title: "pay_claim",
        detail: "Refused (403): A payout over $1,000.00 needs a sign-off",
      }),
      step({
        step_id: 5,
        kind: "error",
        title: "The run failed",
        detail: "The model provider is down",
      }),
    ],
  );
  render(<ClaimPage claimId="CLM-1001" />);
  const steps = await screen.findByRole("list", { name: "Steps" });
  const items = within(steps).getAllByRole("listitem");
  expect(items).toHaveLength(5);
  expect(items[0]?.textContent).toContain("The agent saysReading.");
  expect(items[1]?.textContent).toContain("Read the claim");
  expect(within(items[2]).getByText("get_claim")).toBeDefined();
  expect(items[3]?.textContent).toContain("The backend refused pay_claim");
  expect(items[4]?.textContent).toContain(
    "The run failed: The model provider is down",
  );
});

it("says when there's no such claim", async () => {
  mockApi({});
  render(<ClaimPage claimId="CLM-9999" />);
  expect((await screen.findByRole("alert")).textContent).toBe(
    "No route /api/claims/CLM-9999",
  );
});
