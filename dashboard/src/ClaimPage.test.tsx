import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { Claim, Step } from "./api";
import { ClaimPage } from "./ClaimPage";
import { claim, claimRoutes, history, stubApi } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const decision = {
  decision: "approve" as const,
  payout: 1150,
  reason: "The suitcase was lost by the airline.",
  policy_section: "Section 5, Baggage and Personal Effects",
  decided_at: "2026-12-03T10:00:00+00:00",
};

const waiting: Claim = {
  ...claim,
  claim_id: "CLM-1002",
  status: "waiting_for_signoff",
  decision,
};

const steps: Step[] = [
  { kind: "message", text: "Reading the claim." },
  { kind: "tool_call", text: 'get_claim({"claim_id": "CLM-1001"})' },
  { kind: "tool_result", text: 'get_claim: {"story": "My flight"}' },
].map((step, index) => ({
  ...(step as Pick<Step, "kind" | "text">),
  step_id: index + 1,
  claim_id: "CLM-1001",
  created_at: "2026-12-03T10:00:00+00:00",
}));

it("shows the claim, its policy and its history", async () => {
  stubApi(claimRoutes(claim));
  render(<ClaimPage claimId="CLM-1001" />);
  expect(
    await screen.findByText("My flight home from Rome was canceled."),
  ).toBeDefined();
  expect(screen.getByText("Airport hotel, one night")).toBeDefined();
  expect(screen.getByText("Dinner and breakfast")).toBeDefined();
  expect(screen.getByText("Hotel receipt")).toBeDefined();
  expect(screen.getByText("UnderCover Premium")).toBeDefined();
  expect(screen.getByText("Electronics Plus")).toBeDefined();
  expect(screen.getByText(`${history.name}'s earlier claims`)).toBeDefined();
  expect(screen.getByText("CLM-0412")).toBeDefined();
  expect(screen.getByText("No decision yet.")).toBeDefined();
  expect(
    screen.getByText("The agent has not worked this claim yet."),
  ).toBeDefined();
});

it("shows a decided claim's decision and payment", async () => {
  stubApi(
    claimRoutes({
      ...claim,
      status: "decided",
      decision: { ...decision, payout: 340 },
      payment: { amount: 340, paid_at: "2026-12-03T10:01:00+00:00" },
    }),
  );
  render(<ClaimPage claimId="CLM-1001" />);
  const panel = within(await screen.findByRole("region", { name: "Decision" }));
  expect(panel.getByText("Approve")).toBeDefined();
  expect(panel.getByText("$340.00", { selector: ".payout" })).toBeDefined();
  expect(panel.getByText(decision.reason)).toBeDefined();
  expect(panel.getByText(decision.policy_section)).toBeDefined();
  expect(panel.getByText(/^Paid/)).toBeDefined();
  expect(screen.queryByRole("button")).toBeNull();
});

it("shows a decided claim that is not paid yet", async () => {
  stubApi(
    claimRoutes({
      ...claim,
      status: "decided",
      decision: { ...decision, payout: 340 },
    }),
  );
  render(<ClaimPage claimId="CLM-1001" />);
  expect(await screen.findByText("Not paid yet.")).toBeDefined();
});

it("signs off a claim waiting for sign-off", async () => {
  const fetchMock = stubApi({
    ...claimRoutes(waiting),
    "POST /api/claims/CLM-1002/sign-off": { ...waiting, status: "decided" },
  });
  render(<ClaimPage claimId="CLM-1002" />);
  const button = await screen.findByRole("button", {
    name: "Sign off and pay",
  });
  expect(button).toHaveProperty("disabled", true);
  await screen.findByRole("option", { name: "Marcus Oyelaran" });
  fireEvent.change(screen.getByLabelText("Handler"), {
    target: { value: "HND-02" },
  });
  fireEvent.click(button);
  await waitFor(() => {
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/claims/CLM-1002/sign-off",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ handler_id: "HND-02" }),
      }),
    );
  });
});

it("says when a sign-off fails", async () => {
  stubApi(claimRoutes(waiting));
  render(<ClaimPage claimId="CLM-1002" />);
  await screen.findByRole("option", { name: "Dana Whitfield" });
  fireEvent.change(screen.getByLabelText("Handler"), {
    target: { value: "HND-01" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Sign off and pay" }));
  expect(await screen.findByRole("alert")).toBeDefined();
});

it("shows the steps in order, with results folded away", async () => {
  stubApi(claimRoutes(claim, steps));
  render(<ClaimPage claimId="CLM-1001" />);
  const items = within(
    await screen.findByRole("region", { name: "The agent's steps" }),
  ).getAllByRole("listitem");
  expect(items.map((item) => item.textContent)).toEqual([
    "AgentReading the claim.",
    'Tool callget_claim({"claim_id": "CLM-1001"})',
    'Tool resultResult from get_claim{"story": "My flight"}',
  ]);
  expect(
    screen.getByText("Result from get_claim").closest("details"),
  ).not.toBeNull();
});

it("polls a claim in progress", async () => {
  const fetchMock = stubApi(claimRoutes({ ...claim, status: "in_progress" }));
  render(<ClaimPage claimId="CLM-1001" />);
  expect(
    await screen.findByText(/The agent is working on this claim/),
  ).toBeDefined();
  await waitFor(
    () => {
      const reads = fetchMock.mock.calls.filter(
        ([path]) => path === "/api/claims/CLM-1001",
      );
      expect(reads.length).toBeGreaterThan(1);
    },
    { timeout: 2500 },
  );
});

it("says when a claim cannot load", async () => {
  stubApi({});
  render(<ClaimPage claimId="CLM-9999" />);
  expect(await screen.findByText("Could not load this claim.")).toBeDefined();
});
