import { describe, expect, it } from "vitest";

import { formatDate, formatMoney } from "./format";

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
