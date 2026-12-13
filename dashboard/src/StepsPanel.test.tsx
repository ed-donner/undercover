import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { StepsPanel } from "./StepsPanel";
import { stubApi } from "./testing";
import type { Step } from "./types";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const LONG = `get_policy_wording\n${"The wording. ".repeat(40)}`;

function step(
  step_id: number,
  thread_id: string,
  kind: Step["kind"],
  text: string,
) {
  return {
    step_id,
    thread_id,
    kind,
    text,
    created_at: "2026-12-13T10:00:00+00:00",
  };
}

it("shows the steps of each run in order", async () => {
  stubApi({
    "/api/claims/CLM-1001/steps": [
      step(1, "run-a", "tool_call", "get_claim {}"),
      step(2, "run-a", "message", "I stopped early."),
      step(3, "run-b", "tool_call", "get_policy {}"),
      step(4, "run-b", "tool_result", "get_policy\n{}"),
      step(5, "run-b", "message", "Approved $420.00."),
    ],
  });
  render(<StepsPanel claimId="CLM-1001" live={true} />);
  expect(await screen.findByText("Approved $420.00.")).toBeDefined();
  expect(
    screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent),
  ).toEqual(["Run run-a", "Run run-b"]);
  expect(screen.getAllByRole("listitem").map((li) => li.textContent)).toEqual([
    "Callsget_claim {}",
    "SaysI stopped early.",
    "Callsget_policy {}",
    "Gets backget_policy\n{}",
    "SaysApproved $420.00.",
  ]);
});

it("shortens a long result until Show all is pressed", async () => {
  stubApi({
    "/api/claims/CLM-1001/steps": [step(1, "run-a", "tool_result", LONG)],
  });
  render(<StepsPanel claimId="CLM-1001" live={false} />);
  const toggle = await screen.findByRole("button", { name: "Show all" });
  expect(screen.getByText(/\.\.\.$/)).toBeDefined();
  fireEvent.click(toggle);
  expect(screen.getByRole("button", { name: "Show less" })).toBeDefined();
  expect(screen.getByText(/^get_policy_wording/).textContent).toBe(LONG);
});

it("says when the agent has not worked the claim", async () => {
  stubApi({ "/api/claims/CLM-1001/steps": [] });
  render(<StepsPanel claimId="CLM-1001" live={false} />);
  expect(
    await screen.findByText("The agent has not worked this claim yet."),
  ).toBeDefined();
});
