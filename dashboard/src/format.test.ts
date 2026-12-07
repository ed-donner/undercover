import { expect, it } from "vitest";
import { date, dollars, humanize, time } from "./format";

it("formats money in US dollars", () => {
  expect(dollars(1250)).toBe("$1,250.00");
  expect(dollars(0)).toBe("$0.00");
});

it("formats dates", () => {
  expect(date("2026-06-24")).toBe("Jun 24, 2026");
});

it("formats times", () => {
  expect(time("2026-06-24T10:15:00+00:00")).toMatch(/^Jun 24, \d{1,2}:15/);
});

it("turns codes into words", () => {
  expect(humanize("trip_delay")).toBe("Trip delay");
  expect(humanize("emergency_medical")).toBe("Emergency medical");
});
