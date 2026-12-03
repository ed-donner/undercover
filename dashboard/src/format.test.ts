import { expect, it } from "vitest";
import { dateTime, humanize, money } from "./format";
import { parseRoute } from "./router";

it("formats money in US dollars", () => {
  expect(money(1150)).toBe("$1,150.00");
  expect(money(0)).toBe("$0.00");
  expect(money(1250.5)).toBe("$1,250.50");
});

it("turns identifiers into labels", () => {
  expect(humanize("trip_delay")).toBe("Trip delay");
});

it("formats a time", () => {
  expect(dateTime("2026-06-24T10:30:00+00:00")).toContain("2026");
});

it("reads the route from the hash", () => {
  expect(parseRoute("")).toEqual({ page: "queue" });
  expect(parseRoute("#/")).toEqual({ page: "queue" });
  expect(parseRoute("#/claims/CLM-1001")).toEqual({
    page: "claim",
    claimId: "CLM-1001",
  });
  expect(parseRoute("#/instructions")).toEqual({ page: "instructions" });
});
