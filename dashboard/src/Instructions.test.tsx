import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { Instructions } from "./Instructions";
import { stubFetch } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows the instructions with nothing to edit", async () => {
  stubFetch({
    "/api/instructions": () => ({ text: "Decide from the wording." }),
  });
  render(<Instructions />);
  expect(await screen.findByText("Decide from the wording.")).toBeDefined();
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
});
