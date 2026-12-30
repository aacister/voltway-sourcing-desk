import { describe, expect, it } from "vitest";

import {
  formatCount,
  formatCountry,
  formatDate,
  formatMoney,
  formatName,
  formatSpec,
} from "./format";

describe("formatMoney", () => {
  it("adds the currency and separators", () => {
    expect(formatMoney("1250.00", "USD")).toBe("$1,250.00");
  });

  it("keeps every digit of an amount too long for a number", () => {
    expect(formatMoney("90071992547409931.07", "USD")).toBe("$90,071,992,547,409,931.07");
  });
});

describe("formatDate", () => {
  it("shows the date itself in every time zone", () => {
    expect(formatDate("2027-01-25")).toBe("Jan 25, 2027");
  });
});

describe("names", () => {
  it("turns data into words", () => {
    expect(formatName("battery_cells")).toBe("Battery cells");
    expect(formatCountry("KR")).toBe("South Korea");
    expect(formatCount(300000)).toBe("300,000");
  });
});

describe("formatSpec", () => {
  it.each<[string, string | number | boolean, string, string]>([
    ["capacity_mah", 5000, "Capacity", "5,000 mAh"],
    ["max_continuous_discharge_a", 15, "Max continuous discharge", "15 A"],
    ["min_cycle_life", 800, "Min cycle life", "800"],
    ["size_in", "27.5 x 2.4", "Size", "27.5 x 2.4 in"],
    ["puncture_layer", true, "Puncture layer", "Yes"],
    ["format", "21700 lithium-ion", "Format", "21700 lithium-ion"],
  ])("shows %s with its unit", (key, value, label, text) => {
    expect(formatSpec(key, value)).toEqual([label, text]);
  });
});
