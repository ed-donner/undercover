import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { queueItem, stubApi } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function renderAt(path: string) {
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

const QUEUE = [
  queueItem({}),
  queueItem({
    claim_id: "CLM-1002",
    claimant: "Tom Becker",
    claim_type: "baggage",
    amount_claimed: 1250,
    status: "awaiting_sign_off",
    decision: "approve",
    payout: 1250,
  }),
  queueItem({
    claim_id: "CLM-1003",
    status: "decided",
    decision: "decline",
    payout: 0,
  }),
  queueItem({ claim_id: "CLM-1004", status: "in_progress" }),
];

it("shows the queue in order with links to each claim", async () => {
  stubApi({ "/api/claims": QUEUE });
  renderAt("/");
  const links = await screen.findAllByRole("link", { name: /^CLM-/ });
  expect(links.map((link) => link.textContent)).toEqual([
    "CLM-1001",
    "CLM-1002",
    "CLM-1003",
    "CLM-1004",
  ]);
  expect(links[0]?.getAttribute("href")).toBe("/claims/CLM-1001");
  expect(screen.getByText("Tom Becker")).toBeDefined();
  expect(screen.getAllByText("Trip delay")).toHaveLength(3);
  expect(screen.getAllByText("Jun 24, 2026")).toHaveLength(4);
});

it("counts the claims in each state", async () => {
  stubApi({ "/api/claims": QUEUE });
  renderAt("/");
  const counts = await screen.findByRole("region", {
    name: "Claims by status",
  });
  for (const name of [
    "Waiting: count",
    "In progress: count",
    "Waiting for sign-off: count",
    "Decided: count",
  ]) {
    expect(within(counts).getByLabelText(name).textContent).toBe("1");
  }
});

it("shows each claim's status and decision", async () => {
  stubApi({ "/api/claims": QUEUE });
  renderAt("/");
  const rows = await screen.findAllByRole("row");
  expect(within(rows[2]).getByText("Approved")).toBeDefined();
  expect(within(rows[2]).getAllByText("$1,250.00")).toHaveLength(2);
  expect(within(rows[2]).getByText("Waiting for sign-off")).toBeDefined();
  expect(within(rows[3]).getByText("Declined")).toBeDefined();
});

it("says when the backend is down", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
  renderAt("/");
  expect(await screen.findByText(/isn't responding/)).toBeDefined();
});

it("shows the agent's instructions, read only", async () => {
  stubApi({ "/api/instructions": { content: "# The UnderCover Agent" } });
  renderAt("/instructions");
  expect(await screen.findByText("# The UnderCover Agent")).toBeDefined();
  expect(screen.getByText(/Read only/)).toBeDefined();
  expect(screen.queryByRole("textbox")).toBeNull();
});

it("says when the instructions can't be loaded", async () => {
  stubApi({});
  renderAt("/instructions");
  expect(
    await screen.findByText(/\/api\/instructions not found/),
  ).toBeDefined();
});
