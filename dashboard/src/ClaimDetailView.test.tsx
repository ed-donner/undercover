import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { Detail } from "./App";
import { ClaimDetailView } from "./ClaimDetailView";

afterEach(cleanup);

const claim: Detail = {
  claim_id: "CLM-1005",
  summary: "Delayed flight",
  status: "decided",
  amount_claimed: 1200,
  story: "The flight was delayed.",
  items: [{ description: "Hotel", amount: 1200 }],
  documents: [{ name: "Hotel receipt", content: "Paid $1,200" }],
  activity: [
    {
      kind: "tool_call",
      name: "get_claim",
      message: "Called get_claim.",
      details: { arguments: { claim_id: "CLM-1005" } },
      sources: [],
    },
    {
      kind: "lookup",
      name: "read_section",
      message: "Claims manual section 4.",
      details: {},
      sources: [
        {
          file: "claims_manual.md",
          system: "Claims operations",
          owner: "Claims Operations",
          reviewed: "2026-08-01",
        },
      ],
    },
    {
      kind: "lookup",
      name: "read_section",
      message: "Claims manual section 4.",
      details: {},
      sources: [
        {
          file: "claims_manual.md",
          system: "Claims operations",
          owner: "Claims Operations",
          reviewed: "2026-08-01",
        },
      ],
    },
    {
      kind: "refusal",
      name: "record_decision",
      message: "Claims manual section 14 requires a decision maker.",
      details: { source: "section_14" },
      sources: [],
    },
    {
      kind: "refusal",
      name: "undercover-app___pay_claim",
      message: "Payment refused by the Gateway.",
      details: { source: "gateway" },
      sources: [],
    },
  ],
  decision: {
    decision: "approve",
    payout: 1200,
    reason: "Section 3 covers the delay. Receipts support the costs.",
    section: "Policy wording section 3",
    decided_by: "UnderCover Agent, configuration v1",
    decided_at: "2026-08-28T10:00:00+00:00",
    manual_version: "2026.2",
    calculation: [
      { step: "Hotel and meals", amount: 1350 },
      { step: "Less the deductible", amount: -150 },
    ],
  },
  paid_amount: 1200,
  paid_at: "2026-08-28T10:01:00+00:00",
  paid_by: "Dana Whitfield",
  signed_off: true,
  policy: {
    plan: "premium",
    purchased_on: "2026-04-22",
    add_ons: [],
    travelers: ["Maya Patel"],
    trip: {
      destination: "Rome, Italy",
      departs_on: "2026-06-10",
      returns_on: "2026-06-18",
      trip_cost: 3100,
    },
  },
  customer: { name: "Maya Patel", previous_claims: [] },
  policy_wording: "Section 3",
};

it("shows sourced context, activity kinds and the complete decision", () => {
  render(
    <ClaimDetailView
      selected={claim}
      act={() => Promise.resolve()}
      canApproveOverLimit={true}
    />,
  );

  expect(screen.getByLabelText("Context used")).toBeDefined();
  expect(screen.getByLabelText("Context used").textContent).toContain(
    "Claims Operations",
  );
  expect(
    screen.getAllByText("read_section: Claims manual section 4."),
  ).toHaveLength(1);
  expect(screen.getByText("tool call")).toBeDefined();
  expect(screen.getByText("Section 14 refusal")).toBeDefined();
  expect(screen.getByText("Gateway refusal")).toBeDefined();
  expect(screen.getByLabelText("Decision record")).toBeDefined();
  expect(screen.getByText("UnderCover Agent, configuration v1")).toBeDefined();
  expect(screen.getByText("Claims manual version")).toBeDefined();
  expect(screen.getByText("2026.2")).toBeDefined();
  expect(screen.getByText("Payout calculation")).toBeDefined();
  expect(screen.getByText("Hotel and meals")).toBeDefined();
  expect(screen.getByText("Less the deductible")).toBeDefined();
});

it("shows sent-back history and lets a senior handler send a decision back", () => {
  const act = vi.fn(() => Promise.resolve());
  render(
    <ClaimDetailView
      selected={{
        ...claim,
        status: "waiting_for_signoff",
        sent_back_decisions: [
          {
            decision: {
              decision: "approve",
              payout: 1200,
              reason:
                "Section 3 covers the delay. The receipt supports the cost.",
            },
            note: "Check the amount paid by the other carrier.",
            sent_back_by: "Dana Whitfield",
            sent_back_at: "2026-08-28T10:02:00+00:00",
          },
        ],
      }}
      act={act}
      canApproveOverLimit
    />,
  );

  expect(screen.getByText("Decision sent back")).toBeDefined();
  expect(
    screen.getByText(
      "Handler note: Check the amount paid by the other carrier.",
    ),
  ).toBeDefined();
  expect(screen.getByRole("button", { name: "Sign off" })).toBeDefined();
  fireEvent.change(screen.getByLabelText("Note for the agent"), {
    target: { value: "Please subtract the other carrier's payment." },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send back" }));
  expect(act).toHaveBeenCalledWith("send-back", {
    note: "Please subtract the other carrier's payment.",
  });
});

it("hides sign-off and send-back from a non-senior handler", () => {
  render(
    <ClaimDetailView
      selected={{ ...claim, status: "waiting_for_signoff" }}
      act={() => Promise.resolve()}
      canApproveOverLimit={false}
    />,
  );

  expect(
    screen.getByText(
      "Only a senior handler can sign off or send this claim back.",
    ),
  ).toBeDefined();
  expect(screen.queryByRole("button", { name: "Sign off" })).toBeNull();
  expect(screen.queryByLabelText("Note for the agent")).toBeNull();
});
