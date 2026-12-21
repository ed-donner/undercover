import { expect, it } from "vitest";
import { label, money } from "./format";

it("formats money in US dollars", () => {
  expect(money(1150)).toBe("$1,150.00");
  expect(money(0)).toBe("$0.00");
  expect(money(61.5)).toBe("$61.50");
});

it("turns a code into a label", () => {
  expect(label("trip_delay")).toBe("Trip delay");
  expect(label("baggage")).toBe("Baggage");
});
