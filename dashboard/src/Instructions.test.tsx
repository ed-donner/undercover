import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { Instructions } from "./Instructions";
import { stubFetch } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows both sets of instructions with nothing to edit", async () => {
  stubFetch({
    "/api/instructions": () => ({
      queue: "Plan the run.",
      claim: "Decide from the wording.",
    }),
  });
  render(<Instructions />);
  expect(await screen.findByText("Decide from the wording.")).toBeDefined();
  expect(screen.getByText("Plan the run.")).toBeDefined();
  expect(screen.getByText("Running the queue")).toBeDefined();
  expect(screen.getByText("Working a claim")).toBeDefined();
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
});
