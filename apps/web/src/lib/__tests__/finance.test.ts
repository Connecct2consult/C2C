import { describe, expect, it } from "vitest";
import { cleanAmount, defaultPeriod, formatMonth, isDay, periodFrom, readRecordForm } from "../finance";
import { orgNav, uiPermissions, visibleNav } from "../navigation";

const form = (values: Record<string, string>) => {
  const data = new FormData();
  for (const [k, v] of Object.entries(values)) data.set(k, v);
  return data;
};
const good = { entry_date: "2026-03-05", kind: "expense", category: " Office  rent ", amount: "1,250.5", currency: "usd" };

describe("financial record amounts", () => {
  it("keeps typed amounts exact, as decimal strings", () => {
    expect(cleanAmount("1,250.5")).toBe("1250.50");
    expect(cleanAmount(" 12 ")).toBe("12.00");
    expect(cleanAmount("0.1")).toBe("0.10");
    expect(cleanAmount("007.25")).toBe("7.25");
    expect(cleanAmount("999999999999.99")).toBe("999999999999.99");
  });

  it("refuses what the API would refuse", () => {
    for (const bad of ["", "0", "0.00", "-5", "1.005", "1e5", "12,5.0.1", "abc", "1000000000000"]) {
      expect(cleanAmount(bad), bad).toBeNull();
    }
  });
});

describe("the record form", () => {
  it("tidies and sends what the API takes", () => {
    const read = readRecordForm(form({ ...good, client_id: "not-an-id", description: "" }), "2026-12-27");
    expect(read.body).toEqual({
      entry_date: "2026-03-05",
      kind: "expense",
      category: "Office rent",
      amount: "1250.50",
      currency: "USD",
      description: null,
      client_id: null,
      project_id: null,
    });
  });

  it("names each wrong field", () => {
    const read = readRecordForm(
      form({ entry_date: "2026-02-31", kind: "transfer", category: "", amount: "0", currency: "US$", description: "x".repeat(1001) }),
      "2026-12-27",
    );
    expect(read.errors).toEqual({
      entry_date: "date",
      kind: "kind",
      category: "category",
      amount: "amount",
      currency: "currency",
      description: "description",
    });
    expect(readRecordForm(form({ ...good, entry_date: "2028-01-01" }), "2026-12-27").errors).toEqual({ entry_date: "date" });
    expect(readRecordForm(form({ ...good, entry_date: "1999-12-31" }), "2026-12-27").errors).toEqual({ entry_date: "date" });
  });
});

describe("periods", () => {
  it("defaults to the last 12 months, this one included", () => {
    expect(defaultPeriod("2026-12-27")).toEqual({ start: "2026-01-01", end: "2026-12-27" });
    expect(defaultPeriod("2027-03-02")).toEqual({ start: "2026-04-01", end: "2027-03-02" });
  });

  it("uses the address only when it is a real period that is not too long", () => {
    const today = "2026-12-27";
    expect(periodFrom("2026-03-01", "2026-03-31", today)).toEqual({ start: "2026-03-01", end: "2026-03-31" });
    expect(periodFrom("2026-03-31", "2026-03-01", today)).toEqual(defaultPeriod(today));
    expect(periodFrom("2026-02-30", "2026-03-01", today)).toEqual(defaultPeriod(today));
    expect(periodFrom(["2026-01-01"], undefined, today)).toEqual(defaultPeriod(today));
    expect(periodFrom("2020-01-01", "2026-01-01", today)).toEqual(defaultPeriod(today));
    expect(isDay("2028-02-29")).toBe(true);
    expect(isDay("2027-02-29")).toBe(false);
  });

  it("names months", () => {
    expect(formatMonth("2026-03-01")).toBe("March 2026");
  });
});

describe("who sees the page", () => {
  it("is in the menu only for roles that may read financial records", () => {
    const has = (role: string) => visibleNav(orgNav("o"), uiPermissions(role)).some((i) => i.label === "navFinance");
    expect(["org_owner", "org_admin", "finance_manager"].every(has)).toBe(true);
    expect(["department_manager", "standard_employee", "read_only_viewer"].some(has)).toBe(false);
  });
});
