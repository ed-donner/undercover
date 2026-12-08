import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { mockBackend, waitingClaim } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

function renderAt(path: string) {
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

const decidedClaim = {
  ...waitingClaim,
  claim_id: "CLM-1002",
  status: "decided",
  decision: "approve",
  payout: 1250,
};

it("shows the queue with states, counts and money", async () => {
  mockBackend({
    "/api/claims": [waitingClaim, decidedClaim],
    "/api/runs/latest": null,
  });
  renderAt("/");
  const row = (await screen.findByText("CLM-1002")).closest("tr");
  if (!row) throw new Error("no row");
  expect(within(row).getByText("$1,250.00")).toBeDefined();
  expect(within(row).getByText("Approve")).toBeDefined();
  expect(screen.getAllByText("$420.00")).toHaveLength(2);
  expect(screen.getAllByText("Trip delay", { selector: "td" })).toHaveLength(2);
  const counts = screen.getByRole("list", { name: "Claims by state" });
  expect(within(counts).getByText("Decided").previousSibling?.textContent).toBe(
    "1",
  );
  expect(screen.getByRole("link", { name: "CLM-1001" })).toBeDefined();
});

it("polls the queue for changes", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const fetchMock = mockBackend({
    "/api/claims": [waitingClaim],
    "/api/runs/latest": null,
  });
  renderAt("/");
  await screen.findByText("CLM-1001");
  const before = fetchMock.mock.calls.length;
  await vi.advanceTimersByTimeAsync(2000);
  expect(fetchMock.mock.calls.length).toBeGreaterThan(before);
});

it("shows the agent's instructions read only", async () => {
  mockBackend({
    "/api/instructions": {
      queue: "# UnderCover queue instructions",
      claim: "# UnderCover Agent instructions",
    },
  });
  renderAt("/instructions");
  expect(
    await screen.findByText("# UnderCover queue instructions"),
  ).toBeDefined();
  expect(screen.getByText("# UnderCover Agent instructions")).toBeDefined();
  expect(
    screen.getByRole("heading", { name: "Running the queue" }),
  ).toBeDefined();
  expect(
    screen.getByRole("heading", { name: "Working a claim" }),
  ).toBeDefined();
  expect(screen.queryByRole("textbox")).toBeNull();
});
