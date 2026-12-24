import { useState } from "react";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { PaymentControls } from "./PaymentControls";
import type { Claim } from "./types";

const initial: Claim = {
  claim_id: "CLM-1001",
  customer_name: "Maya",
  state: "waiting_for_sign_off",
  thread_id: "t",
  run_failed: false,
  source: {
    policy_id: "p",
    customer_id: "c",
    summary: "Delay",
    claim_type: "trip_delay",
    amount_claimed: 1000.01,
  },
  decision: {
    thread_id: "t",
    outcome: "approve",
    payout: "1000.01",
    calculation: "Eligible expenses",
    explanation: "Covered. Receipts attached.",
    policy_references: [3],
  },
  sign_off: null,
  payment: null,
};
const signed: Claim = {
  ...initial,
  state: "decided",
  sign_off: {
    handler_id: "h1",
    timestamp: "2026-06-24",
    decision_id: 1,
    amount: "1000.01",
  },
};
const paid: Claim = {
  ...signed,
  payment: { amount: "1000.01", timestamp: "2026-06-24" },
};
const handlers = [
  { handler_id: "h1", name: "Dana", can_approve_over_limit: true },
  { handler_id: "h2", name: "Ineligible", can_approve_over_limit: false },
];

function Workspace() {
  const [claim, setClaim] = useState(initial);
  return (
    <>
      {claim.sign_off && <p>Sign-off retained</p>}
      {claim.payment ? (
        <p>Payment complete</p>
      ) : (
        <PaymentControls claim={claim} onUpdate={setClaim} />
      )}
    </>
  );
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("signs off, retains sign-off after payment failure, and retries payment only", async () => {
  let paymentCalls = 0;
  const fetcher = vi.fn((path: string) => {
    if (path.endsWith("/handlers"))
      return Promise.resolve(new Response(JSON.stringify(handlers)));
    if (path.endsWith("/sign-off"))
      return Promise.resolve(new Response(JSON.stringify(signed)));
    paymentCalls += 1;
    return Promise.resolve(
      paymentCalls === 1
        ? new Response("{}", { status: 503 })
        : new Response(JSON.stringify(paid)),
    );
  });
  vi.stubGlobal("fetch", fetcher);
  render(<Workspace />);
  await screen.findByText("Dana");
  expect(screen.queryByText("Ineligible")).toBeNull();
  expect(screen.getByRole<HTMLButtonElement>("button").disabled).toBe(true);
  fireEvent.change(screen.getByLabelText("Eligible handler"), {
    target: { value: "h1" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Sign off and pay" }));
  expect(screen.getByRole<HTMLButtonElement>("button").disabled).toBe(true);
  expect(await screen.findByRole("alert")).toHaveProperty(
    "textContent",
    expect.stringContaining("503"),
  );
  expect(screen.getByText("Sign-off retained")).toBeDefined();
  fireEvent.click(screen.getByRole("button", { name: "Retry payment" }));
  expect(await screen.findByText("Payment complete")).toBeDefined();
  expect(
    fetcher.mock.calls.filter(([path]) => path.endsWith("/sign-off")),
  ).toHaveLength(1);
  expect(paymentCalls).toBe(2);
});

it("shows failed sign-off without attempting payment", async () => {
  const fetcher = vi.fn((path: string) =>
    Promise.resolve(
      path.endsWith("/handlers")
        ? new Response(JSON.stringify(handlers))
        : new Response("{}", { status: 409 }),
    ),
  );
  vi.stubGlobal("fetch", fetcher);
  render(<Workspace />);
  await screen.findByText("Dana");
  fireEvent.change(screen.getByLabelText("Eligible handler"), {
    target: { value: "h1" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Sign off and pay" }));
  await waitFor(() => {
    expect(screen.getByRole("alert").textContent).toContain("409");
  });
  expect(screen.queryByText("Sign-off retained")).toBeNull();
  expect(
    fetcher.mock.calls.filter(([path]) => path.endsWith("/payment")),
  ).toHaveLength(0);
});

it("shows handler loading errors", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
  render(<Workspace />);
  expect(await screen.findByRole("alert")).toHaveProperty(
    "textContent",
    expect.stringContaining("Could not load"),
  );
});
