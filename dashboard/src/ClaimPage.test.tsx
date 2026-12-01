import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import type { Claim } from "./api";
import {
  approval,
  claim,
  customer,
  decided,
  handlers,
  held,
  mockApi,
  policy,
  refusal,
  step,
} from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

function show(current: Claim, routes: Record<string, unknown> = {}) {
  window.location.hash = `#/claims/${current.claim_id}`;
  const fetchMock = mockApi({
    "GET /api/claims/CLM-1001": current,
    "GET /api/policies/POL-2001": policy,
    "GET /api/customers/CUS-3001": customer,
    "GET /api/claims/CLM-1001/steps": [],
    "GET /api/handlers": handlers,
    ...routes,
  });
  render(<App />);
  return fetchMock;
}

it("shows a waiting claim in full", async () => {
  show(claim);
  expect(await screen.findByText(claim.story)).toBeDefined();
  expect(screen.getByRole("heading", { name: "CLM-1001" })).toBeDefined();
  expect(screen.getAllByText("Waiting").length).toBeGreaterThan(0);
  expect(screen.getByText("Airport hotel, one night")).toBeDefined();
  expect(
    within(
      screen
        .getByText("Noise-canceling headphones")
        .closest("tr") as HTMLElement,
    ).getByText("G-HEADPHONES").className,
  ).toBe("mono");
  expect(
    screen.getByRole("columnheader", { name: "Goods type" }),
  ).toBeDefined();
  expect(screen.getByText("$245.00")).toBeDefined();
  expect(screen.getByText("Total claimed")).toBeDefined();
  expect(screen.getByText("Hotel receipt")).toBeDefined();
  expect(screen.getByText("No decision yet.")).toBeDefined();
  expect(
    screen.getByText("The agent has not worked on this claim yet."),
  ).toBeDefined();

  const policyPanel = within(await screen.findByLabelText("Policy"));
  expect(policyPanel.getByText("UnderCover Premium")).toBeDefined();
  expect(policyPanel.getByText("Electronics Plus")).toBeDefined();
  expect(policyPanel.getByText(/baggage and emergency medical/)).toBeDefined();

  const customerPanel = within(await screen.findByLabelText("Customer"));
  expect(customerPanel.getByText("CLM-0412")).toBeDefined();
  expect(
    customerPanel.getByText("Checked bag arrived 30 hours late in Lisbon"),
  ).toBeDefined();
});

it("shows a policy without add-ons and a customer with no earlier claims", async () => {
  show(claim, {
    "GET /api/policies/POL-2001": {
      ...policy,
      add_ons: [],
      add_on_details: [],
    },
    "GET /api/customers/CUS-3001": { ...customer, previous_claims: [] },
  });
  const policyPanel = within(await screen.findByLabelText("Policy"));
  expect(policyPanel.getByText("None")).toBeDefined();
  const customerPanel = within(await screen.findByLabelText("Customer"));
  expect(customerPanel.getByText("None")).toBeDefined();
});

it("starts the agent on a waiting claim", async () => {
  const fetchMock = show(claim, {
    "POST /api/claims/CLM-1001/run": { thread_id: "t1" },
  });
  const button = await screen.findByRole("button", { name: "Run agent" });
  fireEvent.click(button);
  expect(
    screen
      .getByRole("button", {
        name: "Starting the agent",
      })
      .hasAttribute("disabled"),
  ).toBe(true);
  await waitFor(() => {
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/claims/CLM-1001/run",
      expect.objectContaining({ method: "POST" }),
    );
  });
});

it("says why the agent could not start", async () => {
  show(claim, {
    "POST /api/claims/CLM-1001/run": refusal("Claim CLM-1001 is not waiting."),
  });
  fireEvent.click(await screen.findByRole("button", { name: "Run agent" }));
  expect((await screen.findByRole("alert")).textContent).toBe(
    "Claim CLM-1001 is not waiting.",
  );
  expect(screen.getByRole("button", { name: "Run agent" })).toBeDefined();
});

it("shows the latest run's steps while the agent works", async () => {
  const longResult = `get_policy_wording: ${"x".repeat(400)}`;
  show(
    { ...claim, status: "in_progress" },
    {
      "GET /api/claims/CLM-1001/steps": [
        step(1, "message", "An earlier run", "old"),
        step(2, "tool_call", 'get_claim({"claim_id": "CLM-1001"})'),
        step(3, "tool_result", longResult),
        step(4, "error", "The run failed: timeout"),
      ],
    },
  );
  expect(
    await screen.findByText('get_claim({"claim_id": "CLM-1001"})'),
  ).toBeDefined();
  expect(screen.queryByText("An earlier run")).toBeNull();
  expect(screen.getByText("The agent is working on this claim.")).toBeDefined();
  expect(screen.queryByRole("button", { name: "Run agent" })).toBeNull();
  expect(screen.getByText("Tool call")).toBeDefined();
  expect(screen.getByText("Problem")).toBeDefined();
  const details = screen.getByText(/^get_policy_wording: x+…$/);
  expect(details.tagName).toBe("SUMMARY");
});

it("keeps showing new steps after the decision is recorded", async () => {
  let calls = 0;
  const decision = step(1, "tool_result", "record_decision: Recorded.");
  const payment = step(2, "tool_result", "pay_claim: Paid $420.00.");
  show(decided, {
    "GET /api/claims/CLM-1001/steps": () => {
      calls += 1;
      return Response.json(calls === 1 ? [decision] : [decision, payment]);
    },
  });
  expect(await screen.findByText("record_decision: Recorded.")).toBeDefined();
  expect(
    await screen.findByText("pay_claim: Paid $420.00.", {}, { timeout: 3000 }),
  ).toBeDefined();
});

it("shows a decided and paid claim with its reasons", async () => {
  show(decided);
  const panel = within(await screen.findByLabelText("Decision"));
  expect(panel.getByText("Approved")).toBeDefined();
  expect(panel.getByText(decided.decision?.reason ?? "")).toBeDefined();
  expect(panel.getByText("Section 3, Trip Delay")).toBeDefined();
  expect(panel.getByText("$245.00 + $95.00 + $80.00 = $420.00")).toBeDefined();
  expect(panel.getByText("Paid $420.00 on Nov 6, 2026")).toBeDefined();
});

it("shows an approval that was not paid", async () => {
  show({ ...decided, payment: null });
  const panel = within(await screen.findByLabelText("Decision"));
  expect(panel.getByText("Approved, not paid")).toBeDefined();
});

it("shows a decline with no payment", async () => {
  show({
    ...decided,
    payment: null,
    decision: {
      ...approval,
      decision: "decline",
      payout: 0,
    },
  });
  const panel = within(await screen.findByLabelText("Decision"));
  expect(panel.getByText("Declined")).toBeDefined();
  expect(panel.getByText("No payment")).toBeDefined();
});

it("signs off a payout held over the limit", async () => {
  const fetchMock = show(held, {
    "POST /api/claims/CLM-1001/sign-off": { ...held, status: "decided" },
  });
  const panel = within(await screen.findByLabelText("Decision"));
  expect(panel.getByText("Held for a handler's sign-off")).toBeDefined();
  expect(panel.getByText("Waiting for sign-off.")).toBeDefined();

  const button = panel.getByRole("button", {
    name: "Sign off and pay $2,400.00",
  });
  expect(button.hasAttribute("disabled")).toBe(true);
  await panel.findByRole("option", { name: "Dana Whitfield" });
  fireEvent.change(panel.getByLabelText("Handler"), {
    target: { value: "HND-01" },
  });
  expect(button.hasAttribute("disabled")).toBe(false);
  fireEvent.click(button);
  await waitFor(() => {
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/claims/CLM-1001/sign-off",
      expect.objectContaining({
        body: JSON.stringify({ handler_id: "HND-01" }),
      }),
    );
  });
});

it("says why a sign-off was refused", async () => {
  show(held, {
    "POST /api/claims/CLM-1001/sign-off": refusal(
      "Claim CLM-1001 is not waiting for sign-off.",
    ),
  });
  const panel = within(await screen.findByLabelText("Decision"));
  await panel.findByRole("option", { name: "Marcus Oyelaran" });
  fireEvent.change(panel.getByLabelText("Handler"), {
    target: { value: "HND-02" },
  });
  fireEvent.click(panel.getByRole("button", { name: /Sign off/ }));
  expect((await panel.findByRole("alert")).textContent).toBe(
    "Claim CLM-1001 is not waiting for sign-off.",
  );
});

it("shows the agent's instructions, read only", async () => {
  window.location.hash = "#/instructions";
  mockApi({
    "GET /api/instructions": {
      queue: "You run the queue.",
      detective: "You choose the sections.",
      claim: "You decide one claim.",
    },
  });
  render(<App />);
  const queue = within(
    await screen.findByRole("region", { name: "Running the queue" }),
  );
  expect(queue.getByText("You run the queue.").tagName).toBe("PRE");
  const sections = within(
    screen.getByRole("region", { name: "Choosing the sections" }),
  );
  expect(sections.getByText("You choose the sections.").tagName).toBe("PRE");
  const claim = within(screen.getByRole("region", { name: "Working a claim" }));
  expect(claim.getByText("You decide one claim.").tagName).toBe("PRE");
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
});

it("lists the sections the agent read on its latest run", async () => {
  const read = (threadId: string, sectionId: string, title: string) => ({
    thread_id: threadId,
    section_id: sectionId,
    document: sectionId.startsWith("W") ? "Policy wording" : "Claims manual",
    title,
    read_at: "2026-12-01T10:00:00+00:00",
  });
  show({
    ...decided,
    sections_read: [
      read("t1", "W5", "Baggage and Personal Effects"),
      read("t2", "W3", "Trip Delay"),
      read("t2", "M7.8", "Consequential losses"),
      read("t2", "W3", "Trip Delay"),
    ],
  });
  const panel = within(
    await screen.findByRole("region", { name: "What the agent read" }),
  );
  expect(
    panel.getAllByRole("listitem").map((item) => item.textContent),
  ).toEqual([
    "W3Trip DelayPolicy wording",
    "M7.8Consequential lossesClaims manual",
  ]);
});

it("says when the agent has read nothing, and how often it has failed", async () => {
  show({ ...claim, failures: 1 });
  expect(
    await screen.findByText(
      "The agent has not read the wording or the manual for this claim yet.",
    ),
  ).toBeDefined();
  expect(
    screen.getByText("The agent has failed on this claim once."),
  ).toBeDefined();
  cleanup();
  show({ ...claim, status: "needs_handler", failures: 2 });
  expect(
    await screen.findByText("The agent has failed on this claim 2 times."),
  ).toBeDefined();
  expect(screen.getByText("Left for a handler")).toBeDefined();
  expect(screen.queryByRole("button", { name: "Run agent" })).toBeNull();
});

it("shows what a run cost", async () => {
  show(decided, {
    "GET /api/claims/CLM-1001/steps": [
      step(1, "usage", "3 model calls, 12,895 tokens"),
    ],
  });
  const activity = within(
    await screen.findByRole("region", { name: "Agent activity" }),
  );
  expect(await activity.findByText("Usage")).toBeDefined();
  expect(activity.getByText("3 model calls, 12,895 tokens")).toBeDefined();
});
