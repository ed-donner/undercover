import {
  act,
  cleanup,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { App } from "./App";
import type { Result } from "./api";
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

  expect(
    screen.getAllByRole("columnheader").map((header) => header.textContent),
  ).toEqual([
    "Claim",
    "Summary",
    "Claimed",
    "State",
    "Decision",
    "Payout",
    "Time",
    "Tokens in / out",
    "Cost",
    "Matches handler",
  ]);
  const rows = screen.getAllByRole("row").slice(1);
  expect(rows).toHaveLength(4);
  const first = within(rows[0]);
  expect(
    first.getByRole("link", { name: "CLM-1001" }).getAttribute("href"),
  ).toBe("#/claims/CLM-1001");
  expect(first.getByText("Flight home canceled by the airline")).toBeDefined();
  expect(first.queryByText("Maya Patel")).toBeNull();
  expect(first.getByText("$420.00")).toBeDefined();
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

it("shows each claim's time, tokens, cost and whether it matches the handler", async () => {
  const result = (claimId: string, changes: Partial<Result>): Result => ({
    claim_id: claimId,
    attempts: 1,
    seconds: 12.34,
    input_tokens: 12000,
    output_tokens: 845,
    cost_eur: 0.00213,
    decision_correct: true,
    payout_correct: true,
    handler_decision: "approve",
    handler_payout: 420,
    ...changes,
  });
  mockApi({
    "GET /api/claims": claims,
    "GET /api/results": [
      result("CLM-1001", {
        decision_correct: null,
        payout_correct: null,
        handler_decision: null,
        handler_payout: null,
      }),
      result("CLM-1002", {
        attempts: 2,
        decision_correct: false,
        payout_correct: false,
        handler_decision: "refer",
        handler_payout: 0,
      }),
      result("CLM-1003", { cost_eur: null }),
    ],
  });
  render(<App />);
  const rows = (await screen.findAllByRole("row")).slice(1);
  const pending = within(rows[0]);
  expect(await pending.findByText("12.3 s")).toBeDefined();
  expect(pending.getByText("12,000 / 845")).toBeDefined();
  expect(pending.getByText("€0.0021")).toBeDefined();
  expect(pending.queryByText(/Decision/)).toBeNull();

  const wrong = within(rows[1]);
  expect(wrong.getByText("2 attempts")).toBeDefined();
  expect(wrong.getByText("✗ Decision").className).toBe("match match-wrong");
  expect(wrong.getByText("✗ Payout")).toBeDefined();
  expect(wrong.getByText("✗ Decision").parentElement?.title).toBe(
    "Handler: Referred, $0.00",
  );

  const right = within(rows[2]);
  expect(right.getByText("✓ Decision").className).toBe("match match-right");
  expect(right.getByText("✓ Payout")).toBeDefined();
  expect(right.getByText("Not converted")).toBeDefined();

  const notWorked = rows[3].querySelectorAll("td");
  expect(notWorked[6].textContent).toBe("");
});

it("shows the overall accuracy beside the state counts", async () => {
  const accuracy = {
    claims: 25,
    decisions_right: 25,
    decision_accuracy: 1,
    agent_total: 12027,
    handler_total: 11799,
    payout_accuracy: 0.9806763,
    overall_accuracy: 0.9903382,
  };
  mockApi({ "GET /api/claims": claims, "GET /api/accuracy": accuracy });
  render(<App />);
  const counts = within(await screen.findByLabelText("Claims by state"));
  const label = counts.getByText(
    "Σ decision + payout accuracy compared to actual decisions",
  );
  expect(label.parentElement?.className).toBe("count count-accuracy");
  await waitFor(() => {
    expect(label.previousSibling?.textContent).toBe("99.0%");
  });
  expect(screen.queryByRole("region", { name: "Accuracy" })).toBeNull();
  cleanup();

  mockApi({
    "GET /api/claims": claims,
    "GET /api/accuracy": { ...accuracy, claims: 0, overall_accuracy: null },
  });
  render(<App />);
  const empty = within(await screen.findByLabelText("Claims by state"));
  expect(
    empty.getByText("Σ decision + payout accuracy compared to actual decisions")
      .previousSibling?.textContent,
  ).toBe("—");
});
