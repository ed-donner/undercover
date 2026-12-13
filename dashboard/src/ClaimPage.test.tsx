import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { ClaimPage } from "./ClaimPage";
import {
  CLAIM,
  claimRoutes,
  CUSTOMER,
  stubApi,
  WAITING_CLAIM,
} from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows the claim in full with its decision", async () => {
  stubApi(claimRoutes(CLAIM));
  render(<ClaimPage claimId="CLM-1001" />);
  expect(await screen.findByText(CLAIM.story)).toBeDefined();
  expect(screen.getByText("Approved")).toBeDefined();
  expect(screen.getByText(CLAIM.decision?.reasons ?? "")).toBeDefined();
  expect(screen.getByText("Policy section: 3. Trip Delay")).toBeDefined();
  expect(screen.getByText(/^Paid/).textContent).toBe(
    "Paid $420.00 on Dec 13, 2026",
  );
  expect(screen.getByText("Airport hotel, one night")).toBeDefined();
  expect(screen.getByText("Total claimed")).toBeDefined();
  expect(
    screen.getByText("Hotel Aurelia Fiumicino. Total paid: $245.00."),
  ).toBeDefined();
  expect(await screen.findByText("UnderCover Premium")).toBeDefined();
  expect(screen.getByText("$800.00 after 6 hours")).toBeDefined();
  expect(await screen.findByText(CUSTOMER.email)).toBeDefined();
  expect(screen.getByText(/Checked bag arrived 30 hours late/)).toBeDefined();
});

it("shows a claim waiting for sign-off", async () => {
  stubApi(claimRoutes(WAITING_CLAIM));
  render(<ClaimPage claimId="CLM-1008" />);
  expect(
    await screen.findByText(/the payment waits for a handler's sign-off/),
  ).toBeDefined();
  expect(screen.getAllByText("Waiting for sign-off").length).toBeGreaterThan(0);
});

it("shows a claim with no decision yet", async () => {
  stubApi(
    claimRoutes({
      ...CLAIM,
      state: "waiting",
      decision: null,
      payment: null,
    }),
  );
  render(<ClaimPage claimId="CLM-1001" />);
  expect(await screen.findByText("Not decided yet")).toBeDefined();
});

it("shows an approval that is not paid yet, and a customer with no history", async () => {
  stubApi(
    claimRoutes(
      { ...CLAIM, state: "in_progress", payment: null },
      { "/api/claims/CLM-1001/customer": { ...CUSTOMER, previous_claims: [] } },
    ),
  );
  render(<ClaimPage claimId="CLM-1001" />);
  expect(await screen.findByText("Not paid yet")).toBeDefined();
  const customer = await screen.findByRole("region", { name: "Customer" });
  expect(within(customer).getByText("None")).toBeDefined();
});

it("says when a claim is not found", async () => {
  stubApi({});
  render(<ClaimPage claimId="CLM-9999" />);
  expect(await screen.findByText("Claim not found")).toBeDefined();
});
