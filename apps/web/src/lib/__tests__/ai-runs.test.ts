import { describe, expect, it } from "vitest";
import en from "../../../messages/en.json";
import { FAILURE_KINDS, RUN_PERIODS, purposeKey, runListQuery, secondsBetween } from "../ai-runs";

describe("AI work list filters", () => {
  it("shows the last 7 days unless asked otherwise", () => {
    expect(runListQuery({}).toString()).toBe("days=7&limit=100");
  });
  it("passes on the filters it knows", () => {
    const org = "3f2504e0-4f89-41d3-9a0c-0305e82c3301";
    const qs = runListQuery({ days: "30", status: "failed", failure_kind: "allowance", org_id: org });
    expect(Object.fromEntries(qs)).toEqual({ days: "30", limit: "100", status: "failed", failure_kind: "allowance", org_id: org });
  });
  it("leaves out anything unknown", () => {
    const qs = runListQuery({ days: "9999", status: "x", failure_kind: ["bad", "step"], org_id: "1 or 1=1" });
    expect(qs.toString()).toBe("days=7&limit=100");
  });
});

describe("AI work details", () => {
  it("measures how long something took", () => {
    expect(secondsBetween("2026-12-24T10:00:00Z", "2026-12-24T10:01:05.400Z")).toBe(65);
    expect(secondsBetween("2026-12-24T10:00:00Z", null)).toBeNull();
    expect(secondsBetween(null, null)).toBeNull();
  });
  it("names what a call was for", () => {
    expect(["executive.plan", "finance.work", "executive.consolidate"].map(purposeKey)).toEqual(["plan", "work", "consolidate"]);
  });
  it("has a label for every reason and period", () => {
    for (const k of FAILURE_KINDS) expect(en.aiWork.reason).toHaveProperty(k);
    for (const p of RUN_PERIODS) expect(en.aiWork.period).toHaveProperty(`d${p}`);
  });
});
