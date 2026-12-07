import { act, cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { QueuePage } from "./QueuePage";
import { mockApi, summary } from "./test-utils";

const CLAIMS = [
  summary({}),
  summary({
    claim_id: "CLM-1002",
    customer_name: "Tomás Okafor",
    claim_type: "baggage",
    summary: "Suitcase lost on a connecting flight",
    amount_claimed: 1150,
    status: "waiting_for_sign_off",
    decision: "approve",
    payout: 1150,
  }),
  summary({ claim_id: "CLM-1003", status: "decided", decision: "decline" }),
  summary({ claim_id: "CLM-1004", status: "in_progress" }),
];

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it("lists the claims in queue order with where each stands", async () => {
  mockApi({ "GET /api/claims": CLAIMS });
  render(<QueuePage />);
  const rows = await screen.findAllByRole("row");
  const ids = rows.slice(1).map((row) => within(row).getAllByRole("cell")[0]);
  expect(ids.map((cell) => cell.textContent)).toEqual([
    "CLM-1001",
    "CLM-1002",
    "CLM-1003",
    "CLM-1004",
  ]);
  const second = within(rows[2]);
  expect(second.getByText("Tomás Okafor")).toBeDefined();
  expect(second.getByText("Baggage")).toBeDefined();
  expect(second.getByText("Waiting for sign-off")).toBeDefined();
  expect(second.getByText("Approved")).toBeDefined();
  expect(second.getAllByText("$1,150.00")).toHaveLength(2);
  expect(screen.getByText("Declined")).toBeDefined();
});

it("counts the claims in each status", async () => {
  mockApi({ "GET /api/claims": CLAIMS });
  render(<QueuePage />);
  const counts = await screen.findByRole("list", { name: "Claims by status" });
  expect(
    within(counts)
      .getAllByRole("listitem")
      .map((item) => item.textContent),
  ).toEqual([
    "Waiting 1",
    "In progress 1",
    "Waiting for sign-off 1",
    "Decided 1",
  ]);
});

it("links each claim to its page", async () => {
  mockApi({ "GET /api/claims": CLAIMS });
  render(<QueuePage />);
  const link = await screen.findByRole("link", { name: "CLM-1002" });
  expect(link.getAttribute("href")).toBe("/claims/CLM-1002");
});

it("fetches the queue again every 2 seconds", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const fetchMock = mockApi({ "GET /api/claims": CLAIMS });
  render(<QueuePage />);
  await screen.findByText("CLM-1001");
  expect(fetchMock).toHaveBeenCalledTimes(1);
  await act(() => vi.advanceTimersByTimeAsync(2000));
  expect(fetchMock).toHaveBeenCalledTimes(2);
});

it("says when the queue can't be loaded", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
  render(<QueuePage />);
  expect((await screen.findByRole("alert")).textContent).toContain("offline");
});
