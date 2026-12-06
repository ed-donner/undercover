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
import { stubApi } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const waiting: Claim = {
  claim_id: "CLM-1003",
  policy_id: "POL-2003",
  customer_id: "CUS-3003",
  customer_name: "Aiko Tanaka",
  claim_type: "emergency_medical",
  submitted_on: "2026-07-06",
  incident_date: "2026-06-30",
  incident_location: "Kyoto, Japan",
  summary: "Hospital visit abroad after a fall",
  story: "I fell on the temple steps.",
  items: [{ description: "Hospital bill", category: "medical", amount: 3800 }],
  amount_claimed: 3800,
  documents: [
    { name: "Hospital invoice", type: "invoice", content: "Total: $3,800.00." },
  ],
  status: "waiting",
  decision: null,
  sign_off: null,
  payment: null,
};

const approved = {
  decision: "approve" as const,
  payout: 3800,
  reason: "The fall is covered under Emergency Medical.",
  policy_section: "Section 7. Emergency Medical",
  decided_at: "2026-12-06T10:00:00Z",
};

const awaiting: Claim = {
  ...waiting,
  status: "awaiting_sign_off",
  decision: approved,
};

const paid: Claim = {
  ...awaiting,
  status: "decided",
  sign_off: {
    handler_id: "HND-01",
    handler_name: "Dana Whitfield",
    signed_off_at: "2026-12-06T10:05:00Z",
  },
  payment: { amount: 3800, paid_at: "2026-12-06T10:05:00Z" },
};

const steps: Step[] = [
  {
    id: 1,
    kind: "action",
    text: "Reading claim CLM-1003",
    created_at: "2026-12-06T10:00:00Z",
  },
  {
    id: 2,
    kind: "result",
    text: "A payout over $1,000.00 needs a handler's sign-off.",
    created_at: "2026-12-06T10:00:05Z",
  },
];

function routes(claim: Claim, claimSteps: Step[] = []) {
  return {
    "/api/claims/CLM-1003": claim,
    "/api/claims/CLM-1003/steps": claimSteps,
    "/api/policies/POL-2003": {
      policy_id: "POL-2003",
      plan: "premium",
      add_ons: ["adventure_sports"],
      purchased_on: "2026-05-01",
      trip: {
        destination: "Kyoto, Japan",
        departs_on: "2026-06-25",
        returns_on: "2026-07-05",
        trip_cost: 4000,
      },
      travelers: ["Aiko Tanaka"],
      plan_details: { name: "UnderCover Premium", deductible: 50 },
      add_on_details: [
        { add_on: "adventure_sports", name: "Adventure Sports" },
      ],
    },
    "/api/customers/CUS-3003/claims": {
      customer_id: "CUS-3003",
      previous_claims: [
        {
          claim_id: "CLM-0300",
          filed_on: "2025-02-01",
          claim_type: "baggage_delay",
          summary: "Bag arrived late",
          outcome: "approved",
          amount_paid: 120,
        },
      ],
    },
    "/api/handlers": [
      {
        handler_id: "HND-01",
        name: "Dana Whitfield",
        role: "Senior",
        can_approve_over_limit: true,
      },
      {
        handler_id: "HND-09",
        name: "Trainee",
        role: "Trainee",
        can_approve_over_limit: false,
      },
    ],
  };
}

it("shows a waiting claim in full", async () => {
  stubApi(routes(waiting));
  render(<ClaimPage claimId="CLM-1003" />);
  expect(await screen.findByText("I fell on the temple steps.")).toBeDefined();
  expect(screen.getByText("Waiting")).toBeDefined();
  expect(screen.getByText("No decision yet.")).toBeDefined();
  expect(screen.getByText("Hospital invoice")).toBeDefined();
  expect(screen.getByText("Total: $3,800.00.")).toBeDefined();
  expect(await screen.findByText("UnderCover Premium")).toBeDefined();
  expect(screen.getByText("Adventure Sports")).toBeDefined();
  expect(await screen.findByText("Bag arrived late")).toBeDefined();
  expect(
    screen.getByText("The agent hasn't worked on this claim yet."),
  ).toBeDefined();
});

it("shows the agent's steps while it works", async () => {
  stubApi(routes({ ...waiting, status: "in_progress" }, steps));
  render(<ClaimPage claimId="CLM-1003" />);
  const panel = within(await screen.findByLabelText("Agent's steps"));
  expect(await panel.findByText("Reading claim CLM-1003")).toBeDefined();
  expect(
    panel.getByText("A payout over $1,000.00 needs a handler's sign-off."),
  ).toBeDefined();
  expect(panel.getByText("Working")).toBeDefined();
});

it("shows a decision waiting for sign-off", async () => {
  stubApi(routes(awaiting));
  render(<ClaimPage claimId="CLM-1003" />);
  const panel = within(await screen.findByLabelText("Decision"));
  expect(panel.getByText("Approved")).toBeDefined();
  expect(
    panel.getByText("The fall is covered under Emergency Medical."),
  ).toBeDefined();
  expect(panel.getByText("Section 7. Emergency Medical")).toBeDefined();
  expect(
    panel.getByText(
      "The payment of $3,800.00 is waiting for a handler's sign-off.",
    ),
  ).toBeDefined();
});

it("signs off a payout and shows it paid", async () => {
  const fetchMock = stubApi({
    ...routes(awaiting),
    "POST /api/claims/CLM-1003/sign-off": paid,
  });
  render(<ClaimPage claimId="CLM-1003" />);
  const handler = await screen.findByLabelText("Signing off as");
  await screen.findByRole("option", { name: "Dana Whitfield" });
  expect(screen.queryByRole("option", { name: "Trainee" })).toBeNull();
  const button = screen.getByRole("button", {
    name: "Sign off and pay $3,800.00",
  });
  expect(button.hasAttribute("disabled")).toBe(true);

  fireEvent.change(handler, { target: { value: "HND-01" } });
  stubApi({ ...routes(paid), "POST /api/claims/CLM-1003/sign-off": paid });
  fireEvent.click(button);

  expect(
    await screen.findByText(
      "Paid $3,800.00 on Dec 6, 2026, signed off by Dana Whitfield",
    ),
  ).toBeDefined();
  expect(screen.getByText("Decided")).toBeDefined();
  expect(fetchMock).toHaveBeenCalled();
});

it("says when a sign-off is refused", async () => {
  stubApi({
    ...routes(awaiting),
    "POST /api/claims/CLM-1003/sign-off": new Response(
      JSON.stringify({
        detail: "Claim CLM-1003 is decided, so there is nothing to sign off.",
      }),
      { status: 409 },
    ),
  });
  render(<ClaimPage claimId="CLM-1003" />);
  const handler = await screen.findByLabelText("Signing off as");
  await screen.findByRole("option", { name: "Dana Whitfield" });
  fireEvent.change(handler, { target: { value: "HND-01" } });
  fireEvent.click(screen.getByRole("button", { name: /Sign off/ }));
  expect((await screen.findByRole("alert")).textContent).toBe(
    "Claim CLM-1003 is decided, so there is nothing to sign off.",
  );
});

it("shows an approval not paid yet and a decline", async () => {
  stubApi(
    routes({
      ...waiting,
      status: "in_progress",
      decision: { ...approved, payout: 420 },
    }),
  );
  render(<ClaimPage claimId="CLM-1003" />);
  expect(await screen.findByText("Not paid yet.")).toBeDefined();
  cleanup();

  stubApi(
    routes({
      ...waiting,
      status: "decided",
      decision: { ...approved, decision: "decline", payout: 0 },
    }),
  );
  render(<ClaimPage claimId="CLM-1003" />);
  expect(await screen.findByText("Declined")).toBeDefined();
  expect(screen.queryByText(/Paid|Not paid|waiting for a handler/)).toBeNull();
});

it("shows a paid claim without a sign-off", async () => {
  stubApi(
    routes({
      ...paid,
      sign_off: null,
      payment: { amount: 420, paid_at: "2026-12-06T10:00:00Z" },
    }),
  );
  render(<ClaimPage claimId="CLM-1003" />);
  expect(await screen.findByText("Paid $420.00 on Dec 6, 2026")).toBeDefined();
});

it("says when the claim can't be loaded", async () => {
  stubApi({});
  render(<ClaimPage claimId="CLM-9999" />);
  expect((await screen.findByRole("alert")).textContent).toContain(
    "Couldn't load the claim",
  );
});

it("says when a customer has no earlier claims", async () => {
  stubApi({
    ...routes(waiting),
    "/api/customers/CUS-3003/claims": {
      customer_id: "CUS-3003",
      previous_claims: [],
    },
  });
  render(<ClaimPage claimId="CLM-1003" />);
  expect(await screen.findByText("No earlier claims.")).toBeDefined();
});
