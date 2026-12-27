import { act, cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { Run } from "./api";
import { RunPanel } from "./RunPanel";
import { stubApi } from "./test-utils";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const RUN: Run = {
  run_id: 1,
  max_claims: 5,
  todos: [
    { content: "CLM-1004 Baggage delay", status: "done" },
    { content: "CLM-1001 Trip delay", status: "done" },
    { content: "CLM-1020 Monkey took the sunglasses", status: "in_progress" },
    { content: "CLM-1007 Phone in the shower", status: "left_for_handler" },
    {
      content: "Check for missed claims and write the summary",
      status: "to_do",
    },
  ],
  summary: null,
  started_at: "2026-12-26T22:00:00+00:00",
  finished_at: null,
};

it("shows the run's to-do list with each item's status", async () => {
  stubApi({ "GET /api/runs/current": RUN });
  render(<RunPanel />);
  const list = await screen.findByRole("list", { name: "To-do list" });
  expect(
    within(list)
      .getAllByRole("listitem")
      .map((item) => item.textContent),
  ).toEqual([
    "DoneCLM-1004 Baggage delay",
    "DoneCLM-1001 Trip delay",
    "In progressCLM-1020 Monkey took the sunglasses",
    "Left for a handlerCLM-1007 Phone in the shower",
    "To doCheck for missed claims and write the summary",
  ]);
  expect(screen.getByText(/· up to 5 claims · 2 of 5 done$/)).toBeDefined();
  expect(screen.getByText(/^Started /)).toBeDefined();
  expect(screen.queryByText("Summary")).toBeNull();
});

it("shows the summary once the run is finished", async () => {
  stubApi({
    "GET /api/runs/current": {
      ...RUN,
      summary: "Five claims worked: three approved and paid.",
      finished_at: "2026-12-26T22:05:00+00:00",
    },
  });
  render(<RunPanel />);
  expect(await screen.findByText("Summary")).toBeDefined();
  expect(
    screen.getByText("Five claims worked: three approved and paid."),
  ).toBeDefined();
  expect(screen.getByText(/^Finished /)).toBeDefined();
});

it("says when the run has no to-do list yet", async () => {
  stubApi({ "GET /api/runs/current": { ...RUN, todos: [] } });
  render(<RunPanel />);
  expect(await screen.findByText("No to-do list yet.")).toBeDefined();
  expect(screen.getByText(/0 of 0 done$/)).toBeDefined();
});

it("says when the agent has not run yet", async () => {
  stubApi({ "GET /api/runs/current": null });
  render(<RunPanel />);
  expect(await screen.findByText("The agent has not run yet.")).toBeDefined();
});

it("follows the run as the agent ticks items off", async () => {
  vi.useFakeTimers();
  const routes: Record<string, unknown> = { "GET /api/runs/current": RUN };
  stubApi(routes);
  render(<RunPanel />);
  await act(() => vi.advanceTimersByTimeAsync(0));
  expect(screen.getByText(/2 of 5 done$/)).toBeDefined();

  routes["GET /api/runs/current"] = {
    ...RUN,
    todos: RUN.todos.map((todo) =>
      todo.status === "in_progress" ? { ...todo, status: "done" } : todo,
    ),
  };
  await act(() => vi.advanceTimersByTimeAsync(2000));
  expect(screen.getByText(/3 of 5 done$/)).toBeDefined();
});
