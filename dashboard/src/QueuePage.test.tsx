import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { QueuePage } from "./QueuePage";
import { stubApi, SUMMARIES } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("lists the claims with their states and decisions", async () => {
  stubApi({ "/api/claims": SUMMARIES });
  render(<QueuePage />);
  const rows = await screen.findAllByRole("row");
  expect(rows).toHaveLength(5);
  const sign_off = within(rows[3]);
  expect(
    sign_off.getByRole("link", { name: "CLM-1008" }).getAttribute("href"),
  ).toBe("#/claims/CLM-1008");
  expect(sign_off.getByText("Waiting for sign-off")).toBeDefined();
  expect(sign_off.getByText("Approved $1,250.00")).toBeDefined();
  expect(sign_off.getByText("$2,440.00")).toBeDefined();
  expect(sign_off.getByText("Trip cancellation")).toBeDefined();
  expect(sign_off.getByText("Jun 29, 2026")).toBeDefined();
  expect(within(rows[4]).getByText("Declined")).toBeDefined();
});

it("counts the claims in each state", async () => {
  stubApi({ "/api/claims": SUMMARIES });
  render(<QueuePage />);
  const tiles = await screen.findByRole("region", { name: "Claims by state" });
  expect(tiles.textContent).toBe(
    "1Waiting0In progress1Waiting for sign-off2Decided",
  );
});

it("says when the queue cannot be loaded", async () => {
  stubApi({});
  render(<QueuePage />);
  expect(
    await screen.findByText("The queue could not be loaded"),
  ).toBeDefined();
});
