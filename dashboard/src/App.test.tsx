import { act, cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { mockApi, summary } from "./testing";

beforeEach(() => {
  window.location.hash = "";
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const claims = [
  summary,
  {
    ...summary,
    claim_id: "CLM-1002",
    customer_name: "Ana Ruiz",
    claim_type: "baggage",
    amount_claimed: 1150,
    status: "decided" as const,
    decision: "decline" as const,
    payout: 0,
  },
  {
    ...summary,
    claim_id: "CLM-1003",
    status: "awaiting_signoff" as const,
    decision: "approve" as const,
    payout: 2400,
  },
  { ...summary, claim_id: "CLM-1004", status: "waiting" as const },
];

it("shows the queue with each claim and where it stands", async () => {
  mockApi({ "GET /api/claims": claims });
  render(<App />);
  expect(
    await screen.findByRole("heading", { name: "Claims queue" }),
  ).toBeDefined();

  const rows = screen.getAllByRole("row").slice(1);
  expect(rows).toHaveLength(4);
  const first = within(rows[0]);
  expect(
    first.getByRole("link", { name: "CLM-1001" }).getAttribute("href"),
  ).toBe("#/claims/CLM-1001");
  expect(first.getByText("Maya Patel")).toBeDefined();
  expect(first.getByText("Trip delay")).toBeDefined();
  expect(first.getByText("$420.00")).toBeDefined();
  expect(first.getByText("Jun 24, 2026")).toBeDefined();
  expect(first.getByText("Waiting")).toBeDefined();

  const second = within(rows[1]);
  expect(second.getByText("Declined")).toBeDefined();
  expect(second.getByText("$1,150.00")).toBeDefined();
  expect(second.getByText("$0.00")).toBeDefined();
  const third = within(rows[2]);
  expect(third.getByText("Waiting for sign-off")).toBeDefined();
  expect(third.getByText("$2,400.00")).toBeDefined();
});

it("counts the claims in each state", async () => {
  mockApi({ "GET /api/claims": claims });
  render(<App />);
  const counts = within(await screen.findByLabelText("Claims by state"));
  expect(counts.getByText("Waiting").previousSibling?.textContent).toBe("2");
  expect(counts.getByText("In progress").previousSibling?.textContent).toBe(
    "0",
  );
  expect(
    counts.getByText("Waiting for sign-off").previousSibling?.textContent,
  ).toBe("1");
  expect(counts.getByText("Decided").previousSibling?.textContent).toBe("1");
});

it("refreshes the queue every few seconds", async () => {
  vi.useFakeTimers();
  const fetchMock = mockApi({ "GET /api/claims": claims });
  const queueLoads = () =>
    fetchMock.mock.calls.filter(([path]) => path === "/api/claims").length;
  render(<App />);
  await act(() => vi.advanceTimersByTimeAsync(0));
  expect(queueLoads()).toBe(1);
  await act(() => vi.advanceTimersByTimeAsync(3000));
  expect(queueLoads()).toBe(2);
});

it("keeps the last queue when the backend is unreachable", async () => {
  vi.useFakeTimers();
  const fetchMock = mockApi({ "GET /api/claims": claims });
  render(<App />);
  await act(() => vi.advanceTimersByTimeAsync(0));
  fetchMock.mockRejectedValue(new Error("offline"));
  await act(() => vi.advanceTimersByTimeAsync(3000));
  expect(screen.getAllByRole("row")).toHaveLength(5);
});

it("marks the page in the navigation and follows the hash", () => {
  mockApi({ "GET /api/claims": claims });
  render(<App />);
  const nav = within(screen.getByRole("navigation"));
  expect(
    nav.getByRole("link", { name: "Queue" }).getAttribute("aria-current"),
  ).toBe("page");
  act(() => {
    window.location.hash = "#/instructions";
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
  expect(
    nav
      .getByRole("link", { name: "Agent instructions" })
      .getAttribute("aria-current"),
  ).toBe("page");
});
