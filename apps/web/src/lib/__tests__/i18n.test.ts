import { describe, expect, it } from "vitest";
import en from "../../../messages/en.json";
import { textDirection } from "../../i18n/config";
import { formatDate, formatMoney, formatNumber } from "../format";
import { ORG_ROLES } from "../types";

describe("textDirection", () => {
  it.each([["en", "ltr"], ["ar", "rtl"], ["ar-SA", "rtl"], ["fr", "ltr"], ["hi", "ltr"]])("%s is %s", (l, d) =>
    expect(textDirection(l)).toBe(d),
  );
});

describe("formatting", () => {
  it("formats decimal-string money exactly", () => {
    expect(formatMoney("1234567.89", "USD")).toBe("$1,234,567.89");
    expect(formatMoney("12345678901234567.25", "USD")).toBe("$12,345,678,901,234,567.25");
    expect(formatMoney("-5", "EUR", "fr")).toMatch(/-5,00\s€/);
  });
  it("rejects non-decimal money input", () => {
    expect(() => formatMoney("1e3", "USD")).toThrow();
    expect(() => formatMoney("abc", "USD")).toThrow();
  });
  it("formats numbers and dates per locale", () => {
    expect(formatNumber(1234.5, "en")).toBe("1,234.5");
    expect(formatDate("2026-12-12T23:30:00Z", "en")).toBe("Dec 12, 2026");
  });
});

describe("messages", () => {
  it("has a label for every organisation role", () => {
    for (const key of ORG_ROLES) expect(en.roles).toHaveProperty(key);
  });
});
