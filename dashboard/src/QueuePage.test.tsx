import { act, cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { QueuePage } from "./QueuePage";
import { QUEUE, stubApi } from "./test-utils";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const NO_RUN = { "GET /api/runs/current": null };

it("lists the claims in queue order with their status and decision", async () => {
  stubApi({ "GET /api/claims": QUEUE, ...NO_RUN });
  render(<QueuePage />);
  await screen.findByRole("heading", { name: "Claims queue" });

  const rows = within(screen.getByRole("table")).getAllByRole("row").slice(1);
  expect(rows.map((row) => row.querySelector("td")?.textContent)).toEqual([
    "CLM-1001",
    "CLM-1002",
    "CLM-1003",
    "CLM-1004",
    "CLM-1005",
  ]);
  const signOff = within(rows[1]);
  expect(signOff.getByText("Tom Okafor")).toBeDefined();
  expect(signOff.getByText("Baggage")).toBeDefined();
  expect(signOff.getByText("Waiting for sign-off")).toBeDefined();
  expect(signOff.getByText("Approved")).toBeDefined();
  expect(signOff.getAllByText("$1,150.00")).toHaveLength(2);
  expect(within(rows[2]).getByText("Declined")).toBeDefined();
  expect(within(rows[2]).getByText("$0.00")).toBeDefined();
  expect(within(rows[4]).getByText("Left for a handler")).toBeDefined();
  expect(
    screen.getByRole("link", { name: "CLM-1001" }).getAttribute("href"),
  ).toBe("#/claims/CLM-1001");
});

it("counts the claims in each status", async () => {
  stubApi({ "GET /api/claims": [...QUEUE, QUEUE[0]], ...NO_RUN });
  render(<QueuePage />);
  const counts = await screen.findByRole("list", { name: "Claims by status" });
  expect(
    within(counts)
      .getAllByRole("listitem")
      .map((item) => item.textContent),
  ).toEqual([
    "Waiting2",
    "In progress1",
    "Waiting for sign-off1",
    "Decided1",
    "Left for a handler1",
  ]);
});

it("refreshes every two seconds", async () => {
  vi.useFakeTimers();
  const fetchMock = stubApi({ "GET /api/claims": QUEUE, ...NO_RUN });
  const queueCalls = () =>
    fetchMock.mock.calls.filter(([path]) => path === "/api/claims").length;
  render(<QueuePage />);
  await act(() => vi.advanceTimersByTimeAsync(0));
  expect(queueCalls()).toBe(1);
  await act(() => vi.advanceTimersByTimeAsync(2000));
  expect(queueCalls()).toBe(2);
});

it("says when the queue cannot be loaded", async () => {
  stubApi({
    "GET /api/claims": Response.json(
      { detail: "Server error" },
      { status: 500 },
    ),
    ...NO_RUN,
  });
  render(<QueuePage />);
  expect((await screen.findByRole("alert")).textContent).toBe(
    "The queue could not be loaded. Server error",
  );
});

it("shows the agent's run above the queue", async () => {
  stubApi({ "GET /api/claims": QUEUE, ...NO_RUN });
  render(<QueuePage />);
  const run = await screen.findByRole("region", { name: "The agent's run" });
  expect(
    await within(run).findByText("The agent has not run yet."),
  ).toBeDefined();
});

it("shows that it is loading", () => {
  stubApi({ "GET /api/claims": QUEUE, ...NO_RUN });
  render(<QueuePage />);
  expect(screen.getByText("Loading the queue…")).toBeDefined();
});
