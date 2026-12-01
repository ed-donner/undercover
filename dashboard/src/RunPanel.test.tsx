import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { App } from "./App";
import type { ClaimSummary } from "./api";
import { mockApi, refusal, run, summary } from "./testing";

beforeEach(() => {
  window.location.hash = "";
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const claims: ClaimSummary[] = [
  summary,
  { ...summary, claim_id: "CLM-1004" },
  { ...summary, claim_id: "CLM-1007", status: "needs_handler", failures: 2 },
];

async function runPanel() {
  render(<App />);
  return within(await screen.findByRole("region", { name: "Agent run" }));
}

it("says when the agent has not run the queue yet", async () => {
  mockApi({ "GET /api/claims": claims, "GET /api/runs/latest": null });
  const panel = await runPanel();
  expect(
    await panel.findByText("The agent has not run the queue yet."),
  ).toBeDefined();
  expect(
    panel.getByRole("spinbutton", { name: "Claims to work" }),
  ).toHaveProperty("placeholder", "2");
  expect(panel.getByRole("button", { name: "Run the queue" })).toHaveProperty(
    "disabled",
    false,
  );
});

it("shows the to-do list of a run that is going", async () => {
  mockApi({ "GET /api/claims": claims, "GET /api/runs/latest": run });
  const panel = await runPanel();
  const list = within(await panel.findByRole("list", { name: "To-do list" }));
  const items = list.getAllByRole("listitem").map((item) => item.textContent);
  expect(items).toEqual([
    "DoneDecide CLM-1001",
    "In progressDecide CLM-1004",
    "Left for a handlerDecide CLM-1007",
    "To doCheck for missed claims",
  ]);
  expect(
    list.getByRole("link", { name: "Decide CLM-1004" }).getAttribute("href"),
  ).toBe("#/claims/CLM-1004");
  expect(list.getByText("Left for a handler").className).toBe(
    "badge todo-for_handler",
  );
  expect(panel.getByText(/Running, capped at 5 claims/).textContent).toMatch(
    /1 of 4 done\.$/,
  );
  expect(panel.getByRole("button", { name: "Run the queue" })).toHaveProperty(
    "disabled",
    true,
  );
});

it("shows the summary of a finished run, and of a failed one", async () => {
  mockApi({
    "GET /api/claims": claims,
    "GET /api/runs/latest": {
      ...run,
      status: "finished",
      summary: "Five claims decided.",
    },
  });
  const panel = await runPanel();
  const summary = await panel.findByText("Five claims decided.");
  expect(summary.className).toBe("summary");
  const details = summary.closest("details");
  expect(details?.open).toBe(false);
  fireEvent.click(panel.getByText("Summary for the handlers"));
  expect(details?.open).toBe(true);
  expect(panel.getByText(/^Finished/)).toBeDefined();
  cleanup();

  mockApi({
    "GET /api/claims": claims,
    "GET /api/runs/latest": {
      ...run,
      todos: [],
      status: "failed",
      summary: "The run failed: the model is down",
    },
  });
  const failed = await runPanel();
  expect(
    (await failed.findByText("The run failed: the model is down")).className,
  ).toBe("summary error");
  expect(failed.getByText("Why the run failed")).toBeDefined();
  expect(failed.queryByRole("list", { name: "To-do list" })).toBeNull();
});

function posts(fetchMock: ReturnType<typeof mockApi>) {
  return fetchMock.mock.calls
    .filter(([, init]) => init?.method === "POST")
    .map(([, init]) => init?.body);
}

it("stays disabled from the first click until the run it started ends", async () => {
  const started = { ...run, run_id: "run-2", todos: [] };
  let latest: unknown = null;
  const fetchMock = mockApi({
    "GET /api/claims": claims,
    "GET /api/runs/latest": () => Response.json(latest),
    "POST /api/runs/queue": started,
  });
  const panel = await runPanel();
  const button = panel.getByRole("button", { name: "Run the queue" });
  fireEvent.click(button);
  expect(button).toHaveProperty("disabled", true);
  await waitFor(() => {
    expect(posts(fetchMock)).toEqual(['{"cap":2}']);
  });

  // The page has not seen the new run yet: the button stays off.
  expect(button).toHaveProperty("disabled", true);
  expect(button.textContent).toBe("Starting the run");
  fireEvent.click(button);
  fireEvent.submit(panel.getByRole("form", { name: "Run the queue" }));
  expect(posts(fetchMock)).toHaveLength(1);

  latest = started;
  await waitFor(
    () => {
      expect(button.textContent).toBe("Run the queue");
    },
    { timeout: 3000 },
  );
  expect(button).toHaveProperty("disabled", true);

  latest = { ...started, status: "finished" };
  await waitFor(
    () => {
      expect(button).toHaveProperty("disabled", false);
    },
    { timeout: 3000 },
  );

  // Resetting the data deletes the run: the button must stay usable.
  latest = null;
  await waitFor(
    () => {
      expect(
        panel.getByText("The agent has not run the queue yet."),
      ).toBeDefined();
    },
    { timeout: 3000 },
  );
  expect(button).toHaveProperty("disabled", false);
  expect(button.textContent).toBe("Run the queue");
  fireEvent.click(button);
  await waitFor(() => {
    expect(posts(fetchMock)).toHaveLength(2);
  });
});

it("runs the queue with the cap entered", async () => {
  const fetchMock = mockApi({
    "GET /api/claims": claims,
    "GET /api/runs/latest": null,
    "POST /api/runs/queue": run,
  });
  const panel = await runPanel();
  fireEvent.change(panel.getByRole("spinbutton"), { target: { value: "1" } });
  fireEvent.click(panel.getByRole("button", { name: "Run the queue" }));
  await waitFor(() => {
    expect(posts(fetchMock)).toEqual(['{"cap":1}']);
  });
});

it("shows why a run could not start", async () => {
  mockApi({
    "GET /api/claims": claims,
    "GET /api/runs/latest": null,
    "POST /api/runs/queue": refusal("A run is already going."),
  });
  const panel = await runPanel();
  fireEvent.click(panel.getByRole("button", { name: "Run the queue" }));
  expect((await panel.findByRole("alert")).textContent).toBe(
    "A run is already going.",
  );
});

it("counts and marks the claims left for a handler", async () => {
  mockApi({ "GET /api/claims": claims, "GET /api/runs/latest": null });
  render(<App />);
  const counts = within(
    await screen.findByRole("region", { name: "Claims by state" }),
  );
  expect(counts.getByText("Left for a handler").parentElement?.className).toBe(
    "count count-needs_handler",
  );
  const rows = screen.getAllByRole("row");
  expect(within(rows[3]).getByText("Left for a handler").className).toBe(
    "badge badge-needs_handler",
  );
});
