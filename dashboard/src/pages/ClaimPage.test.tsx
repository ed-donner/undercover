import { cleanup, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { ClaimDetail } from "../api";
import { detail, json, renderAt, stubFetch } from "../testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function showClaim(claim: ClaimDetail) {
  stubFetch({ "/api/claims/CLM-1001": () => json(claim) });
  renderAt("/claims/CLM-1001");
}

it("shows a claim in full", async () => {
  showClaim(detail);
  expect(
    await screen.findByRole("heading", { name: "CLM-1001" }),
  ).toBeDefined();
  expect(
    screen.getByText("My flight home from Rome was canceled."),
  ).toBeDefined();
  expect(screen.getByText("Airport hotel")).toBeDefined();
  expect(screen.getByText("$420.00")).toBeDefined();
  expect(screen.getByText("Flight MA 611 was canceled.")).toBeDefined();
  expect(screen.getByText("UnderCover Premium")).toBeDefined();
  expect(screen.getByText("None")).toBeDefined();
  expect(screen.getByText("CLM-0412")).toBeDefined();
  expect(screen.getByText("No decision yet.")).toBeDefined();
  expect(screen.getByText("Waiting")).toBeDefined();
});

it("shows add-ons and a customer with no earlier claims", async () => {
  showClaim({
    ...detail,
    add_ons: [
      {
        add_on: "electronics_plus",
        name: "Electronics Plus",
        effect: "",
        electronics_per_item_limit: 1200,
      },
    ],
    customer: { ...detail.customer, previous_claims: [] },
  });
  expect(await screen.findByText("Electronics Plus")).toBeDefined();
  expect(screen.getByText("None.")).toBeDefined();
});

it("shows an approval that was paid", async () => {
  showClaim({
    ...detail,
    claim: { ...detail.claim, status: "decided" },
    decision: {
      decision: "approve",
      payout: 420,
      reason: "The delay is covered.",
      policy_section: "Section 3, Trip Delay",
      decided_at: "2026-12-06T08:33:55+00:00",
    },
    payment: {
      amount: 420,
      signed_off_by: null,
      paid_at: "2026-12-06T08:33:56Z",
    },
  });
  expect(await screen.findByText("Approved")).toBeDefined();
  expect(screen.getByText("The delay is covered.")).toBeDefined();
  expect(screen.getByText("Section 3, Trip Delay")).toBeDefined();
  expect(screen.getByText("Paid $420.00")).toBeDefined();
});

it("shows an approval waiting for sign-off", async () => {
  showClaim({
    ...detail,
    claim: { ...detail.claim, status: "awaiting_sign_off" },
    decision: {
      decision: "approve",
      payout: 3750,
      reason: "Covered.",
      policy_section: "Section 7",
      decided_at: "2026-12-06T08:33:55Z",
    },
  });
  expect(
    await screen.findByText(
      "Payment of $3,750.00 waiting for a handler's sign-off",
    ),
  ).toBeDefined();
  expect(screen.getAllByText("Waiting for sign-off").length).toBeGreaterThan(0);
  expect((await screen.findByRole("alert")).textContent).toBe(
    "The handlers could not be loaded.",
  );
});

it("shows an approval not paid yet", async () => {
  showClaim({
    ...detail,
    claim: { ...detail.claim, status: "decided" },
    decision: {
      decision: "approve",
      payout: 420,
      reason: "Covered.",
      policy_section: "Section 3",
      decided_at: "2026-12-06T08:33:55Z",
    },
  });
  expect(await screen.findByText("Not paid yet")).toBeDefined();
});

it("shows a decline with no payment", async () => {
  showClaim({
    ...detail,
    claim: { ...detail.claim, status: "decided" },
    decision: {
      decision: "decline",
      payout: 0,
      reason: "Not covered.",
      policy_section: "Section 9",
      decided_at: "2026-12-06T08:33:55Z",
    },
  });
  expect(await screen.findByText("Declined")).toBeDefined();
  expect(screen.queryByText(/Paid/)).toBeNull();
});

it("says when a claim is not found", async () => {
  stubFetch({});
  renderAt("/claims/CLM-9999");
  expect(
    await screen.findByRole("heading", { name: "Claim not found" }),
  ).toBeDefined();
});

it("says when a claim cannot be loaded", async () => {
  stubFetch({ "/api/claims/CLM-1001": () => json({ detail: "down" }, 500) });
  renderAt("/claims/CLM-1001");
  expect(
    await screen.findByText("The claim could not be loaded."),
  ).toBeDefined();
});
