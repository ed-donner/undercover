import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { InstructionsPage } from "./InstructionsPage";
import { stubApi } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows the instructions, read only", async () => {
  stubApi({ "/api/instructions": { text: "# UnderCover Agent instructions" } });
  render(<InstructionsPage />);
  expect(
    await screen.findByText("# UnderCover Agent instructions"),
  ).toBeDefined();
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
});

it("says when the instructions cannot load", async () => {
  stubApi({});
  render(<InstructionsPage />);
  expect(
    await screen.findByText("Could not load the instructions."),
  ).toBeDefined();
});
