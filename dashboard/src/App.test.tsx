import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { background, claim, stubFetch, summaries } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

it("shows the queue first", async () => {
  stubFetch({ "/api/claims": () => summaries });
  render(<App />);
  expect(await screen.findByText("CLM-1001")).toBeDefined();
});

it("follows the address to a claim, the instructions and back", async () => {
  stubFetch({
    "/api/claims": () => summaries,
    "/api/claims/CLM-1003": () => claim,
    "/api/instructions": () => ({ queue: "Plan.", claim: "Be careful." }),
    ...background,
  });
  window.location.hash = "#/claims/CLM-1003";
  render(<App />);
  expect(await screen.findByText("Covered by the wording.")).toBeDefined();
  window.location.hash = "#/instructions";
  expect(await screen.findByText("Be careful.")).toBeDefined();
  window.location.hash = "#/";
  expect(await screen.findByText("Claims queue")).toBeDefined();
});
