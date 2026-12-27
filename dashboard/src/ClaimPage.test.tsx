import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { Claim } from "./api";
import { ClaimPage } from "./ClaimPage";
import { CLAIM, claimRoutes, stubApi } from "./test-utils";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function open(claim: Claim) {
  const routes = claimRoutes(claim);
  const fetchMock = stubApi(routes);
  render(<ClaimPage claimId={claim.claim_id} />);
  await screen.findByRole("heading", { name: claim.claim_id });
  return { routes, fetchMock };
}

function section(name: string) {
  return within(screen.getByRole("region", { name }));
}

it("shows the claim in full", async () => {
  await open(CLAIM);
  expect(screen.getByText("Decided", { selector: ".chip" })).toBeDefined();
  expect(
    await screen.findByText(
      "Maya Patel · Trip delay in Rome, Italy on Jun 18, 2026 · submitted Jun 24, 2026",
    ),
  ).toBeDefined();

  const story = section("Story");
  expect(story.getByText("Flight home canceled")).toBeDefined();
  expect(story.getByText(/canceled by the airline/)).toBeDefined();

  const items = section("Items claimed");
  expect(items.getByText("Airport hotel, one night")).toBeDefined();
  expect(items.getByText("Accommodation")).toBeDefined();
  expect(items.getByText("$245.00")).toBeDefined();
  expect(
    items.getByRole("row", { name: "Total claimed $340.00" }),
  ).toBeDefined();

  const documents = section("Documents");
  expect(documents.getByText("Hotel receipt")).toBeDefined();
  expect(documents.getByText("Receipt")).toBeDefined();

  const policy = section("Policy");
  expect(await policy.findByText("Premium")).toBeDefined();
  expect(policy.getByText("Electronics plus")).toBeDefined();
  expect(
    policy.getByText("Rome, Italy, Jun 10, 2026 to Jun 18, 2026"),
  ).toBeDefined();
  expect(policy.getByText("$3,100.00")).toBeDefined();
  expect(
    policy.getByText("Apr 22, 2026 through Meridian Air checkout"),
  ).toBeDefined();

  const history = section("Earlier claims");
  expect(history.getByText("CLM-0412")).toBeDefined();
  expect(history.getByText("Approved")).toBeDefined();
  expect(history.getByText("$140.00")).toBeDefined();
});

it("shows the decision, its reasons and the payment", async () => {
  await open(CLAIM);
  const decision = section("Decision");
  expect(decision.getByText("Approved")).toBeDefined();
  expect(decision.getByText("$340.00")).toBeDefined();
  expect(decision.getByText(/crew problem delayed the flight/)).toBeDefined();
  expect(decision.getByText("Section 3, Trip Delay")).toBeDefined();
  expect(decision.getByText(/^Paid \$340\.00 on /)).toBeDefined();
  expect(decision.queryByRole("button")).toBeNull();
});

it("shows the agent's steps with results folded away", async () => {
  await open(CLAIM);
  const steps = section("The agent's steps");
  const items = await steps.findAllByRole("listitem");
  expect(items.map((item) => item.textContent)).toEqual([
    'Called get_claim(claim_id="CLM-1001")',
    'Result from get_claim{"claim_id":"CLM-1001"}',
    "Approved and paid $340.00.",
  ]);
  expect(items[1]?.querySelector("details")?.open).toBe(false);
});

it("lists the sections the agent read, in order", async () => {
  await open(CLAIM);
  const reads = section("What the agent read");
  expect(
    reads.getAllByRole("listitem").map((item) => item.textContent),
  ).toEqual([
    "Policy wording, section 3: Trip Delay",
    "Claims manual, section 10: Meals without receipts",
  ]);
});

it("says when the agent has read nothing yet", async () => {
  await open({ ...CLAIM, reads: [] });
  expect(
    section("What the agent read").getByText("Nothing read yet."),
  ).toBeDefined();
});

it.each([
  ["waiting", 0, "The agent has not started this claim yet."],
  ["in_progress", 0, "The agent is working on this claim."],
  [
    "waiting",
    1,
    "The agent's last attempt failed, so the claim is back in the queue.",
  ],
  [
    "left_for_handler",
    2,
    "The agent could not decide this claim, so it is left for a handler.",
  ],
] as const)(
  "explains a claim %s after %i failures without a decision",
  async (status, failures, text) => {
    await open({ ...CLAIM, status, failures, decision: null, payment: null });
    expect(section("Decision").getByText(text)).toBeDefined();
  },
);

it("shows a failed attempt among the steps", async () => {
  stubApi({
    ...claimRoutes(CLAIM),
    "GET /api/claims/CLM-1001/steps": [
      {
        step_id: 9,
        kind: "error",
        text: "Attempt 1 failed: APITimeoutError: Request timed out. Back in the queue.",
        created_at: "2026-12-20T10:01:00+00:00",
      },
    ],
  });
  render(<ClaimPage claimId="CLM-1001" />);
  const error = await screen.findByText(/^Attempt 1 failed/);
  expect(error.className).toBe("alert");
  expect(error.closest("ol")?.className).toBe("steps");
});

it.each([
  ["decline", "Declined"],
  ["refer", "Referred"],
] as const)("shows a decision to %s with no payment", async (kind, text) => {
  await open({
    ...CLAIM,
    decision: {
      ...(CLAIM.decision as Claim["decision"] & object),
      decision: kind,
      payout: 0,
    },
    payment: null,
  });
  const decision = section("Decision");
  expect(decision.getByText(text)).toBeDefined();
  expect(decision.queryByText("Payment")).toBeNull();
});

it("says when an approval is not paid yet", async () => {
  await open({ ...CLAIM, payment: null });
  expect(section("Decision").getByText("Not paid yet")).toBeDefined();
});

const OVER_LIMIT: Claim = {
  ...CLAIM,
  claim_id: "CLM-1002",
  status: "waiting_for_sign_off",
  decision: { ...(CLAIM.decision as Claim["decision"] & object), payout: 1150 },
  payment: null,
};

it("lets a handler sign off a payout over the limit", async () => {
  const { routes, fetchMock } = await open(OVER_LIMIT);
  const decision = section("Decision");
  expect(decision.getByText("Waiting for a handler's sign-off")).toBeDefined();

  const button = decision.getByRole("button", {
    name: "Sign off and pay $1,150.00",
  });
  expect(button.hasAttribute("disabled")).toBe(true);
  await decision.findByRole("option", { name: "Dana Whitfield" });
  expect(decision.queryByRole("option", { name: "Priya Raman" })).toBeNull();

  const signedOff: Claim = {
    ...OVER_LIMIT,
    status: "decided",
    sign_off: {
      handler_id: "HND-01",
      handler_name: "Dana Whitfield",
      signed_off_at: "2026-12-20T11:00:00+00:00",
    },
    payment: { amount: 1150, paid_at: "2026-12-20T11:00:00+00:00" },
  };
  routes["POST /api/claims/CLM-1002/sign-off"] = signedOff;
  routes["GET /api/claims/CLM-1002"] = signedOff;
  fireEvent.change(decision.getByRole("combobox", { name: "Handler" }), {
    target: { value: "HND-01" },
  });
  fireEvent.click(button);

  expect(
    await decision.findByText(/^Signed off by Dana Whitfield on /),
  ).toBeDefined();
  expect(decision.getByText(/^Paid \$1,150\.00 on /)).toBeDefined();
  expect(decision.queryByRole("button")).toBeNull();
  expect(fetchMock).toHaveBeenCalledWith(
    "/api/claims/CLM-1002/sign-off",
    expect.objectContaining({
      method: "POST",
      body: JSON.stringify({ handler_id: "HND-01" }),
    }),
  );
});

it("says why a sign-off failed", async () => {
  const { routes } = await open(OVER_LIMIT);
  routes["POST /api/claims/CLM-1002/sign-off"] = Response.json(
    { detail: "CLM-1002 is decided, not waiting for sign off" },
    { status: 409 },
  );
  const decision = section("Decision");
  await decision.findByRole("option", { name: "Dana Whitfield" });
  fireEvent.change(decision.getByRole("combobox", { name: "Handler" }), {
    target: { value: "HND-01" },
  });
  fireEvent.click(decision.getByRole("button"));
  expect((await decision.findByRole("alert")).textContent).toBe(
    "CLM-1002 is decided, not waiting for sign off",
  );
});

it("says when a claim cannot be found", async () => {
  stubApi({});
  render(<ClaimPage claimId="CLM-9999" />);
  expect((await screen.findByRole("alert")).textContent).toBe(
    "Claim CLM-9999 could not be loaded. GET /api/claims/CLM-9999 not found",
  );
});
