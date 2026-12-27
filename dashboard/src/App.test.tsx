import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { CLAIM, claimRoutes, QUEUE, stubApi } from "./test-utils";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

it("opens on the queue", async () => {
  stubApi({ "GET /api/claims": QUEUE, "GET /api/runs/current": null });
  render(<App />);
  expect(
    await screen.findByRole("heading", { name: "Claims queue" }),
  ).toBeDefined();
  expect(
    screen.getByRole("link", { name: "Queue" }).getAttribute("aria-current"),
  ).toBe("page");
});

it("follows the address to a claim and back to the queue", async () => {
  stubApi({
    "GET /api/claims": QUEUE,
    "GET /api/runs/current": null,
    ...claimRoutes({ ...CLAIM, claim_id: "CLM-1002" }),
  });
  window.location.hash = "#/claims/CLM-1002";
  render(<App />);
  expect(
    await screen.findByRole("heading", { name: "CLM-1002" }),
  ).toBeDefined();

  window.location.hash = "#/";
  expect(
    await screen.findByRole("heading", { name: "Claims queue" }),
  ).toBeDefined();
});

it("opens the instructions", async () => {
  stubApi({
    "GET /api/instructions": {
      queue: "You organize.",
      claim: "You decide claims.",
    },
  });
  window.location.hash = "#/instructions";
  render(<App />);
  expect(await screen.findByText("You decide claims.")).toBeDefined();
  expect(
    screen
      .getByRole("link", { name: "Instructions" })
      .getAttribute("aria-current"),
  ).toBe("page");
});
