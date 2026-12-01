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
import { mockApi, refusal, summary } from "./testing";

beforeEach(() => {
  window.location.hash = "";
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function resetControls() {
  render(<App />);
  return within(await screen.findByRole("group", { name: "Reset the data" }));
}

it("resets the data after asking to confirm, then reloads the queue", async () => {
  const fetchMock = mockApi({
    "GET /api/claims": [summary],
    "GET /api/runs/latest": null,
    "POST /api/reset": { claims: 25 },
  });
  const controls = await resetControls();
  fireEvent.click(controls.getByRole("button", { name: "Reset the data" }));
  expect(
    controls.getByText(/put every claim back in the queue\?/),
  ).toBeDefined();
  expect(fetchMock.mock.calls.some(([path]) => path === "/api/reset")).toBe(
    false,
  );

  const loadsBefore = fetchMock.mock.calls.filter(
    ([path]) => path === "/api/claims",
  ).length;
  fireEvent.click(controls.getByRole("button", { name: "Yes, reset" }));
  await waitFor(() => {
    expect(
      controls.getByRole("button", { name: "Reset the data" }),
    ).toBeDefined();
  });
  expect(
    fetchMock.mock.calls.filter(([path]) => path === "/api/reset"),
  ).toHaveLength(1);
  await waitFor(() => {
    expect(
      fetchMock.mock.calls.filter(([path]) => path === "/api/claims").length,
    ).toBeGreaterThan(loadsBefore);
  });
});

it("can be cancelled", async () => {
  const fetchMock = mockApi({
    "GET /api/claims": [summary],
    "GET /api/runs/latest": null,
  });
  const controls = await resetControls();
  fireEvent.click(controls.getByRole("button", { name: "Reset the data" }));
  fireEvent.click(controls.getByRole("button", { name: "Cancel" }));
  expect(
    controls.getByRole("button", { name: "Reset the data" }),
  ).toBeDefined();
  expect(fetchMock.mock.calls.some(([path]) => path === "/api/reset")).toBe(
    false,
  );
});

it("says why a reset was refused", async () => {
  mockApi({
    "GET /api/claims": [summary],
    "GET /api/runs/latest": null,
    "POST /api/reset": refusal("A run is already going."),
  });
  const controls = await resetControls();
  fireEvent.click(controls.getByRole("button", { name: "Reset the data" }));
  fireEvent.click(controls.getByRole("button", { name: "Yes, reset" }));
  expect((await controls.findByRole("alert")).textContent).toBe(
    "A run is already going.",
  );
  fireEvent.click(controls.getByRole("button", { name: "Cancel" }));
  expect(controls.queryByRole("alert")).toBeNull();
});
