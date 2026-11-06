import { expect, it } from "vitest";
import { formatDate, formatMoney, formatTime, humanize } from "./format";
import { parseRoute } from "./route";

it("formats money in US dollars", () => {
  expect(formatMoney(1250)).toBe("$1,250.00");
  expect(formatMoney(420)).toBe("$420.00");
  expect(formatMoney(0.3)).toBe("$0.30");
});

it("formats dates and times", () => {
  expect(formatDate("2026-06-24")).toBe("Jun 24, 2026");
  expect(formatDate("2026-11-06T10:00:00+00:00")).toBe("Nov 6, 2026");
  expect(formatTime("2026-11-06T10:00:05Z")).toMatch(/:00:05/);
});

it("turns codes into labels", () => {
  expect(humanize("trip_delay")).toBe("Trip delay");
  expect(humanize("baggage")).toBe("Baggage");
});

it("parses routes", () => {
  expect(parseRoute("")).toEqual({ page: "queue" });
  expect(parseRoute("#/")).toEqual({ page: "queue" });
  expect(parseRoute("#/claims/CLM-1001")).toEqual({
    page: "claim",
    claimId: "CLM-1001",
  });
  expect(parseRoute("#/instructions")).toEqual({ page: "instructions" });
  expect(parseRoute("#/nowhere")).toEqual({ page: "queue" });
});
