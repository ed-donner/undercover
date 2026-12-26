import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { CLAIM, claimRoutes, stubApi, SUMMARIES } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

it("shows that the backend is up, and the queue", async () => {
  stubApi({ "/api/health": { status: "ok" }, "/api/claims": SUMMARIES });
  render(<App />);
  expect(await screen.findByText("Backend: up")).toBeDefined();
  expect(
    await screen.findByRole("heading", { name: "Claims queue" }),
  ).toBeDefined();
});

it("shows that the backend is down", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
  render(<App />);
  expect(await screen.findByText("Backend: down")).toBeDefined();
});

it("follows the hash to a claim and to the instructions", async () => {
  stubApi({
    ...claimRoutes(CLAIM),
    "/api/claims": SUMMARIES,
    "/api/instructions": { text: "Decide by the wording." },
  });
  window.location.hash = "#/claims/CLM-1001";
  render(<App />);
  expect(await screen.findByText(CLAIM.story)).toBeDefined();

  act(() => {
    window.location.hash = "#/instructions";
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
  expect(await screen.findByText("Decide by the wording.")).toBeDefined();
  expect(
    screen
      .getByRole("link", { name: "Instructions" })
      .getAttribute("aria-current"),
  ).toBe("page");
});
