import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { Queue } from "./Queue";
import { run, stubFetch, summaries } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows every state and decision in US dollars", async () => {
  stubFetch({ "/api/claims": () => summaries });
  render(<Queue />);
  await screen.findByText("CLM-1001");
  for (const state of [
    "Waiting",
    "In progress",
    "Waiting for sign-off",
    "Decided",
    "Needs a handler",
  ]) {
    expect(screen.getByText(state)).toBeDefined();
  }
  expect(screen.getByText("Approve $3,750.00")).toBeDefined();
  expect(screen.getByText("Decline")).toBeDefined();
  expect(screen.getAllByText("$420.00")).toHaveLength(5);
  expect(screen.queryByRole("region", { name: "Current run" })).toBeNull();
});

it("shows the current run's to-do list", async () => {
  stubFetch({ "/api/claims": () => summaries, "/api/runs/latest": () => run });
  render(<Queue />);
  expect(await screen.findByText("Current run")).toBeDefined();
  expect(screen.getByText("CLM-1002 baggage")).toBeDefined();
  for (const status of ["To do", "Done", "Left for a handler"]) {
    expect(screen.getByText(status)).toBeDefined();
  }
  expect(screen.getAllByText("In progress")).toHaveLength(2);
  expect(screen.getByText(/3 of 4 items/)).toBeDefined();
});

it("shows the summary once the run is finished", async () => {
  stubFetch({
    "/api/claims": () => summaries,
    "/api/runs/latest": () => ({
      ...run,
      cap: 1,
      todos: [],
      summary: "One claim worked.",
    }),
  });
  render(<Queue />);
  expect(await screen.findByText("One claim worked.")).toBeDefined();
  expect(screen.getByText("Last run")).toBeDefined();
  expect(screen.getByText(/up to 1 claim\./)).toBeDefined();
  expect(
    screen.getByText("The agent has not planned its work yet."),
  ).toBeDefined();
});

it("refreshes the queue", async () => {
  vi.useFakeTimers();
  const calls = stubFetch({ "/api/claims": () => summaries });
  render(<Queue />);
  await vi.advanceTimersByTimeAsync(3100);
  expect(calls.length).toBeGreaterThanOrEqual(2);
  vi.useRealTimers();
});
