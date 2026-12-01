import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { mockApi, summary } from "./testing";

beforeEach(() => {
  window.location.hash = "";
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function accuracyPanel() {
  render(<App />);
  return within(await screen.findByRole("region", { name: "Accuracy" }));
}

it("says when no claim has been decided", async () => {
  mockApi({
    "GET /api/claims": [summary],
    "GET /api/accuracy": {
      claims: 0,
      decisions_right: 0,
      decision_accuracy: null,
      agent_total: 0,
      handler_total: 0,
      payout_accuracy: null,
      overall_accuracy: null,
    },
  });
  const panel = await accuracyPanel();
  expect(
    await panel.findByText("No claims have been decided yet."),
  ).toBeDefined();
});

it("shows the overall, decision and payout accuracy", async () => {
  mockApi({
    "GET /api/claims": [summary],
    "GET /api/accuracy": {
      claims: 15,
      decisions_right: 14,
      decision_accuracy: 14 / 15,
      agent_total: 9830,
      handler_total: 10250,
      payout_accuracy: 0.9572649,
      overall_accuracy: 0.9452991,
    },
  });
  const panel = await accuracyPanel();
  const value = async (label: string) =>
    (await panel.findByText(label)).nextElementSibling?.textContent;
  expect(await value("Overall")).toBe("94.5%");
  expect(await value("Decisions")).toBe("93.3%");
  expect(await value("Payouts")).toBe("95.7%");
  expect(
    panel.getByText("14 of 15 decisions match the handlers'"),
  ).toBeDefined();
  expect(
    panel.getByText("$9,830.00 paid out, against the handlers' $10,250.00"),
  ).toBeDefined();
});
