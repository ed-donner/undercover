import { expect, it } from "vitest";
import { date, money, words } from "./format";

it("formats money in US dollars", () => {
  expect(money(1150)).toBe("$1,150.00");
  expect(money(0)).toBe("$0.00");
  expect(money(1350.5)).toBe("$1,350.50");
});

it("formats dates", () => {
  expect(date("2026-06-24")).toBe("Jun 24, 2026");
});

it("turns identifiers into words", () => {
  expect(words("trip_delay")).toBe("Trip delay");
  expect(words("emergency_medical")).toBe("Emergency medical");
});
