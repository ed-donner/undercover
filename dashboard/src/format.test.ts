import { expect, it } from "vitest";
import { date, money, time, words } from "./format";

it("formats money in US dollars", () => {
  expect(money(1250)).toBe("$1,250.00");
  expect(money(0)).toBe("$0.00");
});

it("turns identifiers into words", () => {
  expect(words("trip_delay")).toBe("Trip delay");
});

it("formats dates and times", () => {
  expect(date("2026-06-24")).toBe("Jun 24, 2026");
  expect(time("2026-06-24T13:05:09")).toBe("1:05:09 PM");
});
