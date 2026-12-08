import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, expect, it, vi } from "vitest";
import type { Claim } from "../api";
import { App } from "../App";
import { fullClaim, mockBackend } from "../testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const policy = {
  policy_id: "POL-2001",
  plan: "premium",
  add_ons: [],
  purchased_on: "2026-04-22",
  trip: {
    destination: "Rome, Italy",
    departs_on: "2026-06-10",
    returns_on: "2026-06-18",
    trip_cost: 3100,
  },
  travelers: ["Maya Patel"],
  plan_details: { name: "UnderCover Premium", deductible: 50 },
};

const customer = {
  customer_id: "CUS-3001",
  name: "Maya Patel",
  customer_since: "2023-04-11",
  previous_claims: [
    {
      claim_id: "CLM-0412",
      filed_on: "2024-08-19",
      claim_type: "baggage_delay",
      summary: "Checked bag arrived 30 hours late",
      outcome: "approved",
      amount_paid: 140,
    },
  ],
};

const handlers = [
  { handler_id: "HND-01", name: "Dana Whitfield", role: "Senior" },
  { handler_id: "HND-02", name: "Marcus Oyelaran", role: "Handler" },
];

function showClaim(claim: Claim, steps: unknown[] = [], slowHandlers = false) {
  const fetchMock = mockBackend({
    "/api/claims/CLM-1001": claim,
    "/api/claims/CLM-1001/steps": steps,
    "/api/claims/CLM-1001/sign-off": claim,
    "/api/policies/POL-2001": policy,
    "/api/customers/CUS-3001": customer,
    "/api/handlers": handlers,
  });
  const respond = fetchMock.getMockImplementation();
  if (slowHandlers && respond) {
    fetchMock.mockImplementation(async (path: string) => {
      if (path === "/api/handlers") {
        await new Promise((resolve) => setTimeout(resolve, 50));
      }
      return respond(path);
    });
  }
  render(
    <MemoryRouter initialEntries={["/claims/CLM-1001"]}>
      <App />
    </MemoryRouter>,
  );
  return fetchMock;
}

const approved: Claim = {
  ...fullClaim,
  status: "decided",
  decision: "approve",
  payout: 420,
  reason: "Covered delay with receipts.",
  policy_section: "3. Trip Delay",
  paid_amount: 420,
};

it("shows a waiting claim in full", async () => {
  showClaim(fullClaim);
  expect(await screen.findByText(fullClaim.story)).toBeDefined();
  expect(screen.getByText("Airport hotel")).toBeDefined();
  expect(screen.getByText("Hotel receipt")).toBeDefined();
  expect(screen.getByText("No decision yet.")).toBeDefined();
  expect(
    screen.getByText("The agent has not started on this claim."),
  ).toBeDefined();
  expect(await screen.findByText("UnderCover Premium")).toBeDefined();
  expect(
    await screen.findByText(/Checked bag arrived 30 hours late/),
  ).toBeDefined();
});

it("shows a decision, its reason and the agent's steps", async () => {
  showClaim(approved, [
    { kind: "tool_call", text: "get_claim(claim_id=CLM-1001)", created_at: "" },
    { kind: "thinking", text: "Approved.", created_at: "" },
  ]);
  expect(await screen.findByText("Covered delay with receipts.")).toBeDefined();
  expect(screen.getByText("Policy section: 3. Trip Delay")).toBeDefined();
  expect(screen.getByText(/^Paid/)).toBeDefined();
  expect(await screen.findByText("get_claim(claim_id=CLM-1001)")).toBeDefined();
  expect(screen.getByText("Calls")).toBeDefined();
});

it("lists the sections the agent read and labels errors", async () => {
  showClaim(fullClaim, [
    { kind: "read", text: "Claims manual: 9. Repeat claims", created_at: "" },
    { kind: "error", text: "RuntimeError: Provider error", created_at: "" },
  ]);
  const panel = (
    await screen.findByRole("heading", { name: "What the agent read" })
  ).closest("section");
  if (!panel) throw new Error("no panel");
  expect(
    within(panel).getByText("Claims manual: 9. Repeat claims"),
  ).toBeDefined();
  expect(screen.getByText("Error")).toBeDefined();
  expect(screen.getByText("RuntimeError: Provider error")).toBeDefined();
});

it("says when the agent has read nothing", async () => {
  showClaim(fullClaim, []);
  expect(
    await screen.findByText("The agent has not read any sections yet."),
  ).toBeDefined();
});

it("signs off a payout over the limit", async () => {
  const fetchMock = showClaim({
    ...approved,
    status: "awaiting_signoff",
    payout: 1250,
    paid_amount: null,
  });
  const select = await screen.findByRole("combobox");
  await screen.findByRole("option", { name: "Marcus Oyelaran" });
  fireEvent.change(select, { target: { value: "HND-02" } });
  fireEvent.click(screen.getByRole("button", { name: "Sign off" }));
  await vi.waitFor(() => {
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/claims/CLM-1001/sign-off",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ handler_id: "HND-02" }),
      }),
    );
  });
});

it("shows who signed off a payment", async () => {
  showClaim({
    ...approved,
    payout: 1250,
    paid_amount: 1250,
    signed_off_by: "HND-01",
  });
  expect(
    await screen.findByText(/after sign-off by Dana Whitfield/),
  ).toBeDefined();
});

it("signs off as the first handler when the handlers load late", async () => {
  const fetchMock = showClaim(
    {
      ...approved,
      status: "awaiting_signoff",
      payout: 1250,
      paid_amount: null,
    },
    [],
    true,
  );
  await screen.findByRole("option", { name: "Dana Whitfield" });
  fireEvent.click(screen.getByRole("button", { name: "Sign off" }));
  await vi.waitFor(() => {
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/claims/CLM-1001/sign-off",
      expect.objectContaining({
        body: JSON.stringify({ handler_id: "HND-01" }),
      }),
    );
  });
});
