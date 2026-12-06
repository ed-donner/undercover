import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { Instructions } from "./Instructions";
import { stubApi } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows the instructions read only", async () => {
  stubApi({ "/api/instructions": { text: "# The UnderCover Agent" } });
  render(<Instructions />);
  expect(await screen.findByText("# The UnderCover Agent")).toBeDefined();
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
});

it("says when the instructions can't be loaded", async () => {
  stubApi({});
  render(<Instructions />);
  expect((await screen.findByRole("alert")).textContent).toContain(
    "Couldn't load the instructions",
  );
});
