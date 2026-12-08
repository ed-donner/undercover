import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, expect, it, vi } from "vitest";
import type { Run } from "../api";
import { App } from "../App";
import { mockBackend, waitingClaim } from "../testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const run: Run = {
  run_id: 1,
  cap: 5,
  started_at: "2026-12-08T15:00:00+00:00",
  finished_at: null,
  summary: null,
  todos: [
    { claim_id: "CLM-1001", text: "CLM-1001: trip delay", status: "done" },
    { claim_id: "CLM-1002", text: "CLM-1002: lost bag", status: "in_progress" },
    { claim_id: "CLM-1003", text: "CLM-1003: medical", status: "to_do" },
    { claim_id: "CLM-1004", text: "CLM-1004: theft", status: "handler" },
  ],
};

function showQueue(latest: Run | null) {
  mockBackend({ "/api/claims": [waitingClaim], "/api/runs/latest": latest });
  render(
    <MemoryRouter>
      <App />
    </MemoryRouter>,
  );
}

it("says when there has been no run", async () => {
  showQueue(null);
  expect(await screen.findByText("No run yet.")).toBeDefined();
});

it("shows the to-do list of a run in progress", async () => {
  showQueue(run);
  const list = await screen.findByRole("list", { name: "To-do list" });
  const items = within(list).getAllByRole("listitem");
  expect(items.map((item) => item.textContent)).toEqual([
    "DoneCLM-1001: trip delay",
    "In progressCLM-1002: lost bag",
    "To doCLM-1003: medical",
    "Left for a handlerCLM-1004: theft",
  ]);
  expect(screen.getByText(/Up to 5 claims/)).toBeDefined();
  expect(screen.getByText(/The agent is working/)).toBeDefined();
  expect(screen.queryByRole("heading", { name: "Summary" })).toBeNull();
});

it("shows the summary of a finished run", async () => {
  showQueue({
    ...run,
    finished_at: "2026-12-08T15:02:00+00:00",
    summary: "Worked 4 claims.",
  });
  expect(await screen.findByText("Worked 4 claims.")).toBeDefined();
  expect(screen.getByText(/Finished/)).toBeDefined();
});

it("says when the agent has not planned yet", async () => {
  showQueue({ ...run, todos: [] });
  expect(
    await screen.findByText("The agent has not planned its work yet."),
  ).toBeDefined();
});
