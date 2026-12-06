import { cleanup, fireEvent, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { json, renderAt, stubFetch, summaries } from "../testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows the agent's instructions, read only", async () => {
  stubFetch({
    "/api/instructions": () =>
      json({ text: "# The UnderCover Agent\n\nDecide **carefully**." }),
  });
  renderAt("/instructions");
  expect(
    await screen.findByRole("heading", { name: "The UnderCover Agent" }),
  ).toBeDefined();
  expect(screen.getByText("carefully").tagName).toBe("STRONG");
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
});

it("says when the instructions cannot be loaded", async () => {
  stubFetch({});
  renderAt("/instructions");
  expect(
    await screen.findByText("The instructions could not be loaded."),
  ).toBeDefined();
});

it("links the queue and the instructions from the header", async () => {
  stubFetch({
    "/api/claims": () => json(summaries),
    "/api/instructions": () => json({ text: "# Instructions" }),
  });
  renderAt("/");
  await screen.findByText("CLM-1001");
  fireEvent.click(screen.getByRole("link", { name: "Agent instructions" }));
  expect(
    await screen.findByRole("heading", { name: "Instructions" }),
  ).toBeDefined();
  fireEvent.click(screen.getByRole("link", { name: "Queue" }));
  expect(await screen.findByText("CLM-1001")).toBeDefined();
});
