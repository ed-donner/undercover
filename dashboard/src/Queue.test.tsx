import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { Queue } from "./Queue";
import { stubFetch, summaries } from "./testing";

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
  ]) {
    expect(screen.getByText(state)).toBeDefined();
  }
  expect(screen.getByText("Approve $3,750.00")).toBeDefined();
  expect(screen.getByText("Decline")).toBeDefined();
  expect(screen.getAllByText("$420.00")).toHaveLength(4);
});

it("refreshes the queue", async () => {
  vi.useFakeTimers();
  const calls = stubFetch({ "/api/claims": () => summaries });
  render(<Queue />);
  await vi.advanceTimersByTimeAsync(3100);
  expect(calls.length).toBeGreaterThanOrEqual(2);
  vi.useRealTimers();
});
