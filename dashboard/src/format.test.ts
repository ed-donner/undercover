import { expect, it } from "vitest";
import { date, label, money, time } from "./format";

it("formats money in US dollars", () => {
  expect(money(1250)).toBe("$1,250.00");
  expect(money(0)).toBe("$0.00");
  expect(money(42.5)).toBe("$42.50");
});

it("formats dates without shifting the day", () => {
  expect(date("2026-06-24")).toBe("Jun 24, 2026");
  expect(date("2026-12-17T23:30:00+00:00")).toBe("Dec 17, 2026");
});

it("formats times", () => {
  expect(time("2026-12-17T22:15:24+00:00")).toMatch(
    /^\d{1,2}:\d{2}:\d{2} [AP]M$/,
  );
});

it("turns codes into labels", () => {
  expect(label("trip_delay")).toBe("Trip delay");
  expect(label("baggage")).toBe("Baggage");
});
