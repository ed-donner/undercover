import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { claim, mockApi, summary } from "./test-utils";

beforeEach(() => {
  window.history.pushState(null, "", "/");
  mockApi({
    "GET /api/claims": [summary({})],
    "GET /api/claims/CLM-1001": claim({}),
    "GET /api/claims/CLM-1001/steps": [],
    "GET /api/policies/POL-2001": {
      policy_id: "POL-2001",
      customer_id: "CUS-3001",
      plan: "premium",
      add_ons: [],
      purchased_on: "2026-04-22",
      sold_through: "Meridian Air checkout",
      trip: {
        destination: "Rome, Italy",
        departs_on: "2026-06-10",
        returns_on: "2026-06-18",
        trip_cost: 3100,
      },
      travelers: ["Maya Patel"],
      status: "active",
    },
    "GET /api/customers/CUS-3001/claim-history": {
      customer_id: "CUS-3001",
      name: "Maya Patel",
      customer_since: "2023-04-11",
      previous_claims: [],
    },
    "GET /api/handlers": [],
    "GET /api/instructions": { instructions: "You are the UnderCover Agent." },
  });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows the queue first", async () => {
  render(<App />);
  expect(
    await screen.findByRole("heading", { name: "Claims queue" }),
  ).toBeDefined();
});

it("goes to a claim's page and back to the queue", async () => {
  render(<App />);
  fireEvent.click(await screen.findByRole("link", { name: "CLM-1001" }));
  expect(window.location.pathname).toBe("/claims/CLM-1001");
  expect(
    await screen.findByRole("heading", { name: /Flight home canceled/ }),
  ).toBeDefined();

  act(() => {
    window.history.back();
  });
  expect(
    await screen.findByRole("heading", { name: "Claims queue" }),
  ).toBeDefined();
});

it("goes to the agent's instructions", async () => {
  render(<App />);
  fireEvent.click(screen.getByRole("link", { name: "Agent instructions" }));
  expect(
    await screen.findByText("You are the UnderCover Agent."),
  ).toBeDefined();
});

it("leaves a modified click to the browser", () => {
  render(<App />);
  fireEvent.click(screen.getByRole("link", { name: "Agent instructions" }), {
    ctrlKey: true,
  });
  expect(window.location.pathname).toBe("/");
});

it("says when there's no page at an address", () => {
  window.history.pushState(null, "", "/nowhere");
  render(<App />);
  expect(screen.getByText(/There's no page here/)).toBeDefined();
});
