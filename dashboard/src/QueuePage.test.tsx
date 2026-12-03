import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { ClaimSummary } from "./api";
import { QueuePage } from "./QueuePage";
import { queue, stubApi } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

const worked: ClaimSummary[] = queue.map((claim, index) => {
  if (index === 0) {
    return { ...claim, status: "decided", decision: "approve", payout: 420 };
  }
  if (index === 1) {
    return {
      ...claim,
      amount_claimed: 1150,
      status: "waiting_for_signoff",
      decision: "approve",
      payout: 1150,
    };
  }
  if (index === 2) return { ...claim, status: "in_progress" };
  return claim;
});

it("lists every claim with its status", async () => {
  stubApi({ "/api/claims": queue });
  render(<QueuePage />);
  const rows = await screen.findAllByRole("row");
  expect(rows).toHaveLength(26);
  expect(within(rows[1]).getByText("CLM-1001")).toBeDefined();
  expect(within(rows[25]).getByText("CLM-1025")).toBeDefined();
  expect(
    within(screen.getByRole("table")).getAllByText("Waiting"),
  ).toHaveLength(25);
});

it("counts the claims by status", async () => {
  stubApi({ "/api/claims": worked });
  render(<QueuePage />);
  const counts = await screen.findByLabelText("Claims by status");
  expect(
    within(counts)
      .getAllByRole("term")
      .map((term) => term.textContent),
  ).toEqual(["Waiting", "In progress", "Waiting for sign-off", "Decided"]);
  expect(
    within(counts)
      .getAllByRole("definition")
      .map((count) => count.textContent),
  ).toEqual(["22", "1", "1", "1"]);
});

it("shows amounts, decisions and payouts", async () => {
  stubApi({ "/api/claims": worked });
  render(<QueuePage />);
  const row = (await screen.findByText("CLM-1002")).closest("tr");
  expect(row).not.toBeNull();
  const cells = within(row as HTMLElement);
  expect(cells.getAllByText("$1,150.00")).toHaveLength(2);
  expect(cells.getByText("Approve")).toBeDefined();
  expect(cells.getByText("Waiting for sign-off")).toBeDefined();
  const decided = within(
    screen.getByText("CLM-1001").closest("tr") as HTMLElement,
  );
  expect(decided.getByText("Decided")).toBeDefined();
  expect(decided.getAllByText("$420.00")).toHaveLength(2);
});

it("opens a claim from its row", async () => {
  stubApi({ "/api/claims": queue });
  render(<QueuePage />);
  fireEvent.click(await screen.findByRole("link", { name: "CLM-1001" }));
  await vi.waitFor(() => {
    expect(window.location.hash).toBe("#/claims/CLM-1001");
  });
});

it("says when the queue cannot load", async () => {
  stubApi({});
  render(<QueuePage />);
  expect(await screen.findByText("Could not load the queue.")).toBeDefined();
});
