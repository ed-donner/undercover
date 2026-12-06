import { act, cleanup, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { json, renderAt, stubFetch, summaries } from "../testing";
import { QUEUE_REFRESH_MS } from "./QueuePage";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it("lists the queue with counts by status", async () => {
  stubFetch({ "/api/claims": () => json(summaries) });
  renderAt("/");
  const rows = await screen.findAllByRole("row");
  expect(rows).toHaveLength(4);
  const first = within(rows[1]);
  expect(
    first.getByRole("link", { name: "CLM-1001" }).getAttribute("href"),
  ).toBe("/claims/CLM-1001");
  expect(first.getByText("Maya Patel")).toBeDefined();
  expect(first.getByText("Trip delay")).toBeDefined();
  expect(first.getByText("$420.00")).toBeDefined();
  expect(first.getByText("Jun 24, 2026")).toBeDefined();
  expect(first.getByText("Decided")).toBeDefined();
  const counts = within(screen.getByRole("list", { name: "Claims by status" }));
  expect(counts.getAllByRole("listitem").map((li) => li.textContent)).toEqual([
    "2Waiting",
    "0In progress",
    "0Waiting for sign-off",
    "1Decided",
  ]);
});

it("refreshes the queue", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const fetchMock = stubFetch({ "/api/claims": () => json(summaries) });
  renderAt("/");
  await screen.findByText("CLM-1001");
  const calls = fetchMock.mock.calls.length;
  await act(() => vi.advanceTimersByTimeAsync(QUEUE_REFRESH_MS));
  expect(fetchMock.mock.calls.length).toBeGreaterThan(calls);
});

it("says when the queue cannot be loaded", async () => {
  stubFetch({ "/api/claims": () => json({ detail: "down" }, 500) });
  renderAt("/");
  expect(
    await screen.findByText("The queue could not be loaded."),
  ).toBeDefined();
});
