import { describe, expect, it } from "vitest";
import { platformNav, visibleNav } from "../navigation";
import { centsText, fromCents, toCents, toCredits } from "../plans";

describe("plan amounts", () => {
  it("reads prices exactly", () => {
    expect(["299", "$1,499", "299.5", "0.07", " 19.99 ", "0"].map(toCents)).toEqual([29900, 149900, 29950, 7, 1999, 0]);
    expect(toCents("")).toBeNull();
    for (const bad of ["-1", "1.234", "abc", "1e3", "9999999", "1.2.3"]) expect(toCents(bad)).toBeUndefined();
  });

  it("writes them back the same", () => {
    for (const c of [0, 7, 1999, 29900, 29950]) {
      expect(toCents(fromCents(c))).toBe(c);
      expect(toCents(centsText(c))).toBe(c);
    }
    expect(fromCents(null)).toBe("");
    expect(centsText(29905)).toBe("299.05");
  });

  it("reads credits: empty means not decided, never zero", () => {
    expect(["", "0", "1,000", "2.5"].map(toCredits)).toEqual([null, 0, 1000, 2.5]);
    for (const bad of ["-1", "100001", "x", "1.2345"]) expect(toCredits(bad)).toBeUndefined();
  });
});

it("only staff who manage plans see Plans in the menu", () => {
  const sees = (p: string[]) => visibleNav(platformNav(), new Set(p)).some((i) => i.label === "navStaffPlans");
  expect(sees(["platform.config.manage"])).toBe(true);
  expect(sees(["platform.orgs.read"])).toBe(false);
});
