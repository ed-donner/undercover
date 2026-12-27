import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { InstructionsPage } from "./InstructionsPage";
import { stubApi } from "./test-utils";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows the instructions for the queue and for a claim, read only", async () => {
  stubApi({
    "GET /api/instructions": {
      queue: "# Running the queue\n\nYou organize the work.",
      claim: "# Working a claim\n\nYou decide claims.",
    },
  });
  render(<InstructionsPage />);
  const queue = await screen.findByRole("region", {
    name: "Running the queue",
  });
  expect(within(queue).getByText(/You organize the work\./)).toBeDefined();
  const claim = screen.getByRole("region", { name: "Working a claim" });
  expect(within(claim).getByText(/You decide claims\./)).toBeDefined();
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
});
