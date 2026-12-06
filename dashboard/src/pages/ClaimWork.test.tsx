import { act, cleanup, fireEvent, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { ClaimDetail, Step } from "../api";
import { detail, handlers, json, renderAt, stubFetch } from "../testing";
import { CLAIM_REFRESH_MS } from "./ClaimPage";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const at = "2026-12-06T08:33:55Z";

const steps: Step[] = [
  {
    step_id: 1,
    thread_id: "t",
    kind: "tool_call",
    name: "get_claim",
    content: '{"claim_id": "CLM-1001"}',
    created_at: at,
  },
  {
    step_id: 2,
    thread_id: "t",
    kind: "tool_result",
    name: "get_policy_wording",
    content: "# The policy wording",
    created_at: at,
  },
  {
    step_id: 3,
    thread_id: "t",
    kind: "message",
    name: "agent",
    content: "Approved for **$420.00**.",
    created_at: at,
  },
];

const held: ClaimDetail = {
  ...detail,
  claim: { ...detail.claim, status: "awaiting_sign_off" },
  decision: {
    decision: "approve",
    payout: 1350,
    reason: "Covered.",
    policy_section: "Section 7",
    decided_at: at,
  },
};

it("shows each step, with tool inputs and folded results", async () => {
  stubFetch({
    "/api/claims/CLM-1001": () =>
      json({ ...detail, claim: { ...detail.claim, status: "decided" }, steps }),
  });
  renderAt("/claims/CLM-1001");
  expect(await screen.findByText("get_claim")).toBeDefined();
  expect(screen.getByText(/"claim_id": "CLM-1001"/)).toBeDefined();
  expect(screen.getByText("$420.00", { selector: "strong" })).toBeDefined();
  const result = screen.getByText("# The policy wording");
  const fold = result.closest("details");
  expect(fold?.open).toBe(false);
  fireEvent.click(screen.getByText("get_policy_wording"));
  expect(fold?.open).toBe(true);
});

it("says when the agent has not started", async () => {
  stubFetch({ "/api/claims/CLM-1001": () => json(detail) });
  renderAt("/claims/CLM-1001");
  expect(
    await screen.findByText("The agent has not started on this claim."),
  ).toBeDefined();
});

it("refreshes while the agent works, then stops", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const states: ClaimDetail[] = [
    detail,
    { ...detail, claim: { ...detail.claim, status: "in_progress" }, steps },
    { ...held, steps },
  ];
  let call = 0;
  const fetchMock = stubFetch({
    "/api/claims/CLM-1001": () => json(states[Math.min(call++, 2)]),
  });
  renderAt("/claims/CLM-1001");
  expect(await screen.findByText("Waiting")).toBeDefined();
  await act(() => vi.advanceTimersByTimeAsync(CLAIM_REFRESH_MS));
  expect(await screen.findByText("In progress")).toBeDefined();
  expect(screen.getByText("The agent said")).toBeDefined();
  await act(() => vi.advanceTimersByTimeAsync(CLAIM_REFRESH_MS));
  expect(await screen.findByText("Approved")).toBeDefined();
  const calls = fetchMock.mock.calls.length;
  await act(() => vi.advanceTimersByTimeAsync(CLAIM_REFRESH_MS * 3));
  expect(fetchMock.mock.calls).toHaveLength(calls);
});

it("lets a handler sign off a held payment", async () => {
  let signedOff = false;
  const fetchMock = stubFetch({
    "/api/handlers": () => json(handlers),
    "/api/claims/CLM-1001": () =>
      json(
        signedOff
          ? {
              ...held,
              claim: { ...held.claim, status: "decided" },
              payment: {
                amount: 1350,
                signed_off_by: { handler_id: "HND-01", name: "Dana Whitfield" },
                paid_at: at,
              },
            }
          : held,
      ),
    "POST /api/claims/CLM-1001/sign-off": () => {
      signedOff = true;
      return json({});
    },
  });
  renderAt("/claims/CLM-1001");
  expect(
    await screen.findByRole("heading", {
      name: "Sign off the payment of $1,350.00",
    }),
  ).toBeDefined();
  const button = screen.getByRole("button", { name: "Sign off" });
  expect((button as HTMLButtonElement).disabled).toBe(true);
  await screen.findByRole("option", { name: /Dana Whitfield/ });
  fireEvent.change(screen.getByLabelText("Handler"), {
    target: { value: "HND-01" },
  });
  fireEvent.click(button);
  expect(
    await screen.findByText("Paid $1,350.00, signed off by Dana Whitfield"),
  ).toBeDefined();
  expect(screen.queryByRole("button", { name: "Sign off" })).toBeNull();
  const post = fetchMock.mock.calls.find(([, init]) => init?.method === "POST");
  expect(post?.[1]?.body).toBe('{"handler_id":"HND-01"}');
});

it("shows the backend's message when sign-off fails", async () => {
  stubFetch({
    "/api/handlers": () => json(handlers),
    "/api/claims/CLM-1001": () => json(held),
    "POST /api/claims/CLM-1001/sign-off": () =>
      json({ detail: "Claim CLM-1001 is not waiting for sign-off" }, 409),
  });
  renderAt("/claims/CLM-1001");
  await screen.findByRole("option", { name: /Dana Whitfield/ });
  fireEvent.change(screen.getByLabelText("Handler"), {
    target: { value: "HND-01" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Sign off" }));
  expect((await screen.findByRole("alert")).textContent).toBe(
    "Claim CLM-1001 is not waiting for sign-off",
  );
});

it("keeps refreshing after the decision until the agent's final reply", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const decided: ClaimDetail = {
    ...held,
    claim: { ...held.claim, status: "decided" },
    decision: {
      decision: "approve",
      payout: 420,
      reason: "Covered.",
      policy_section: "Section 3",
      decided_at: at,
    },
  };
  const states: ClaimDetail[] = [
    { ...decided, steps: steps.slice(0, 2) },
    {
      ...decided,
      steps,
      payment: { amount: 420, signed_off_by: null, paid_at: at },
    },
  ];
  let call = 0;
  const fetchMock = stubFetch({
    "/api/claims/CLM-1001": () => json(states[Math.min(call++, 1)]),
  });
  renderAt("/claims/CLM-1001");
  expect(await screen.findByText("Not paid yet")).toBeDefined();
  await act(() => vi.advanceTimersByTimeAsync(CLAIM_REFRESH_MS));
  expect(await screen.findByText("Paid $420.00")).toBeDefined();
  const calls = fetchMock.mock.calls.length;
  await act(() => vi.advanceTimersByTimeAsync(CLAIM_REFRESH_MS * 3));
  expect(fetchMock.mock.calls).toHaveLength(calls);
});

it("stops refreshing a claim that is not found", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const fetchMock = stubFetch({});
  renderAt("/claims/CLM-9999");
  await screen.findByRole("heading", { name: "Claim not found" });
  const calls = fetchMock.mock.calls.length;
  await act(() => vi.advanceTimersByTimeAsync(CLAIM_REFRESH_MS * 3));
  expect(fetchMock.mock.calls).toHaveLength(calls);
});
