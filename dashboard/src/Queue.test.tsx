import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { Queue } from "./Queue";
import { stubApi, summary } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const claims = [
  summary({}),
  summary({
    claim_id: "CLM-1003",
    claim_type: "emergency_medical",
    amount_claimed: 3800,
    status: "awaiting_sign_off",
    decision: "approve",
    payout: 3800,
  }),
  summary({
    claim_id: "CLM-1004",
    status: "decided",
    decision: "decline",
    payout: 0,
  }),
];

it("lists the claims with their status, decision and payout", async () => {
  stubApi({ "/api/claims": claims });
  render(<Queue />);
  const row = (await screen.findByRole("link", { name: "CLM-1003" })).closest(
    "tr",
  );
  if (!row) throw new Error("no row");
  const cells = within(row);
  expect(cells.getByText("Emergency medical")).toBeDefined();
  expect(cells.getByText("Waiting for sign-off")).toBeDefined();
  expect(cells.getByText("Approved")).toBeDefined();
  expect(cells.getAllByText("$3,800.00")).toHaveLength(2);
  expect(
    screen.getByRole("link", { name: "CLM-1003" }).getAttribute("href"),
  ).toBe("#/claims/CLM-1003");
  expect(screen.getByText("Declined")).toBeDefined();
  expect(screen.getAllByText("Jun 24, 2026")).toHaveLength(3);
});

it("counts the claims in each status", async () => {
  stubApi({ "/api/claims": claims });
  render(<Queue />);
  const tiles = within(await screen.findByLabelText("Claims by status"));
  expect(tiles.getByText("Waiting").previousSibling?.textContent).toBe("1");
  expect(tiles.getByText("In progress").previousSibling?.textContent).toBe("0");
  expect(
    tiles.getByText("Waiting for sign-off").previousSibling?.textContent,
  ).toBe("1");
  expect(tiles.getByText("Decided").previousSibling?.textContent).toBe("1");
});

it("refreshes as the agent works", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const fetchMock = stubApi({ "/api/claims": claims });
  render(<Queue />);
  await screen.findByRole("link", { name: "CLM-1001" });
  await vi.advanceTimersByTimeAsync(3000);
  expect(fetchMock.mock.calls.length).toBeGreaterThanOrEqual(2);
});

it("says when the queue can't be loaded", async () => {
  stubApi({});
  render(<Queue />);
  expect((await screen.findByRole("alert")).textContent).toContain(
    "Couldn't load the queue",
  );
});

it("says it is loading", () => {
  stubApi({ "/api/claims": claims });
  render(<Queue />);
  expect(screen.getByText("Loading the queue")).toBeDefined();
});
