import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { InstructionsPage } from "./InstructionsPage";
import { mockApi } from "./test-utils";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows the instructions, read only", async () => {
  mockApi({
    "GET /api/instructions": {
      instructions: "You are the UnderCover Agent.\n\n## How to work a claim",
    },
  });
  render(<InstructionsPage />);
  expect(
    await screen.findByText(/You are the UnderCover Agent\./),
  ).toBeDefined();
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
});

it("says when the instructions can't be loaded", async () => {
  mockApi({
    "GET /api/instructions": () =>
      new Response("Internal Server Error", {
        status: 500,
        statusText: "Internal Server Error",
      }),
  });
  render(<InstructionsPage />);
  expect((await screen.findByRole("alert")).textContent).toContain(
    "Internal Server Error",
  );
});
