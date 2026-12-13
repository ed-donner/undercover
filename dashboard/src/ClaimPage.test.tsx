import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { ClaimPage } from "./ClaimPage";
import type { Claim } from "./api";
import { background, claim, stubFetch } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

it("shows the decision, reasons, steps, documents and background", async () => {
  stubFetch({ "/api/claims/CLM-1003": () => claim, ...background });
  render(<ClaimPage claimId="CLM-1003" />);
  expect(await screen.findByText("Covered by the wording.")).toBeDefined();
  expect(screen.getByText("Approve $3,750.00")).toBeDefined();
  expect(
    screen.getByText("Policy: Section 7, Emergency Medical"),
  ).toBeDefined();
  expect(screen.getByText("get_claim CLM-1003")).toBeDefined();
  expect(screen.getByText("Sections read")).toBeDefined();
  expect(screen.getByText("Claims manual, 9. Repeat claims")).toBeDefined();
  expect(
    screen.getByText("Read Claims manual, 9. Repeat claims"),
  ).toBeDefined();
  expect(screen.getByText("Attempt 1 failed: model timed out").className).toBe(
    "error",
  );
  expect(screen.getByText("Approved, payment waits.")).toBeDefined();
  expect(
    screen.getByText("Hospital bill", { selector: "summary" }),
  ).toBeDefined();
  expect(await screen.findByText(/Bag arrived late/)).toBeDefined();
  expect(screen.getByText(/add-ons: Adventure sports/)).toBeDefined();
});

it("shows no steps and no decision before the agent starts", async () => {
  const waiting: Claim = {
    ...claim,
    state: "waiting" as const,
    decision: null,
    steps: [],
  };
  stubFetch({
    "/api/claims/CLM-1003": () => waiting,
    ...background,
    "/api/customers/CUS-3003": () => ({
      customer_id: "CUS-3003",
      name: "Maya Patel",
      customer_since: "2023-04-11",
      previous_claims: [],
    }),
  });
  render(<ClaimPage claimId="CLM-1003" />);
  expect(await screen.findByText("No steps yet.")).toBeDefined();
  expect(screen.queryByText("Sections read")).toBeNull();
  expect(await screen.findByText("None.")).toBeDefined();
  expect(screen.queryByText("Decision")).toBeNull();
});

it("polls while the claim is in progress and stops once it is decided", async () => {
  vi.useFakeTimers();
  let current: Claim = {
    ...claim,
    state: "in_progress" as const,
    decision: null,
    steps: [],
  };
  const calls = stubFetch({
    "/api/claims/CLM-1003": () => current,
    ...background,
  });
  render(<ClaimPage claimId="CLM-1003" />);
  await act(() => vi.advanceTimersByTimeAsync(100));
  await act(() => vi.advanceTimersByTimeAsync(2100));
  const polled = calls.filter((c) => c.endsWith("CLM-1003")).length;
  expect(polled).toBeGreaterThanOrEqual(2);
  current = { ...claim, state: "decided" as const };
  await act(() => vi.advanceTimersByTimeAsync(2100));
  const settled = calls.filter((c) => c.endsWith("CLM-1003")).length;
  await act(() => vi.advanceTimersByTimeAsync(6000));
  expect(calls.filter((c) => c.endsWith("CLM-1003"))).toHaveLength(settled);
});

it("signs off with the chosen handler, then pays", async () => {
  const calls = stubFetch({
    "/api/claims/CLM-1003": () => claim,
    "/api/claims/CLM-1003/sign-off": () => ({}),
    "/api/claims/CLM-1003/payment": () => ({}),
    ...background,
  });
  render(<ClaimPage claimId="CLM-1003" />);
  const picker = await screen.findByRole("combobox");
  await screen.findByText("Marcus Oyelaran");
  fireEvent.change(picker, { target: { value: "HND-02" } });
  fireEvent.click(
    screen.getByRole("button", { name: /Sign off and pay \$3,750.00/ }),
  );
  await vi.waitFor(() => {
    expect(calls).toContain("POST /api/claims/CLM-1003/payment");
  });
  expect(calls.indexOf("POST /api/claims/CLM-1003/sign-off")).toBeLessThan(
    calls.indexOf("POST /api/claims/CLM-1003/payment"),
  );
});

it("shows what was paid and no sign-off once decided", async () => {
  stubFetch({
    "/api/claims/CLM-1003": () => ({ ...claim, state: "decided", paid: 3750 }),
    ...background,
  });
  render(<ClaimPage claimId="CLM-1003" />);
  expect(await screen.findByText("Paid $3,750.00.")).toBeDefined();
  expect(screen.queryByRole("button")).toBeNull();
});
