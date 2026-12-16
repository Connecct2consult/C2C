import { describe, expect, it } from "vitest";
import { followUpState, isOpen, leadListQuery, parseLeadForm, percent } from "../sales";

const OWNER = "3f2b8a9e-1c4d-4e5f-9a6b-7c8d9e0f1a2b";

function form(values: Record<string, string>): FormData {
  const f = new FormData();
  for (const [k, v] of Object.entries(values)) f.set(k, v);
  return f;
}

const base = { name: "Sara Khan", stage: "new", source: "referral", interest: "advisory" };

describe("leadListQuery", () => {
  it("keeps known filters and drops anything else", () => {
    const qs = leadListQuery({
      q: "  acme ",
      stage: "proposal",
      source: "nope",
      owner_id: OWNER,
      follow_up: "overdue",
      open_only: "true",
      page: "3",
      evil: "x",
    });
    expect(Object.fromEntries(qs)).toEqual({
      limit: "25",
      q: "acme",
      stage: "proposal",
      owner_id: OWNER,
      follow_up: "overdue",
      open_only: "true",
      offset: "50",
    });
  });
  it("ignores a bad owner id, page and stage", () => {
    expect(Object.fromEntries(leadListQuery({ owner_id: "1 OR 1=1", page: "-2", stage: "won;" }))).toEqual({ limit: "25" });
  });
});

describe("parseLeadForm", () => {
  it("builds a create payload and leaves empty fields out", () => {
    const { payload, fieldErrors } = parseLeadForm(form({ ...base, company: "", owner_id: OWNER }), "create");
    expect(fieldErrors).toEqual({});
    expect(payload).toEqual({ ...base, owner_id: OWNER });
  });
  it("clears emptied fields on update", () => {
    const { payload } = parseLeadForm(form({ ...base, company: "", email: "" }), "update");
    expect(payload.company).toBeNull();
    expect(payload.email).toBeNull();
    expect(payload.owner_id).toBeNull();
    expect(payload.estimated_value).toBeNull();
    expect(payload.currency).toBeNull();
  });
  it("needs a currency with a value and checks money and dates", () => {
    expect(parseLeadForm(form({ ...base, estimated_value: "12,500.50" }), "create").fieldErrors).toEqual({
      currency: "currencyNeeded",
    });
    const ok = parseLeadForm(form({ ...base, estimated_value: "12,500.50", currency: "usd" }), "create");
    expect(ok.payload).toMatchObject({ estimated_value: "12500.50", currency: "USD" });
    const bad = parseLeadForm(
      form({ ...base, estimated_value: "1.234", currency: "US", next_follow_up: "2026-02-30", email: "x@" }),
      "create",
    );
    expect(bad.fieldErrors).toEqual({ estimated_value: "money", currency: "currency", next_follow_up: "date", email: "email" });
  });
  it("only keeps a lost reason when the stage is lost", () => {
    expect(parseLeadForm(form({ ...base, lost_reason: "Budget" }), "create").payload.lost_reason).toBeUndefined();
    expect(parseLeadForm(form({ ...base, stage: "lost", lost_reason: "Budget" }), "create").payload.lost_reason).toBe("Budget");
  });
  it("rejects unknown choices and a missing name", () => {
    const { fieldErrors } = parseLeadForm(form({ name: "S", stage: "maybe", source: "", interest: "ai" }), "create");
    expect(fieldErrors).toEqual({ name: "tooShort", stage: "required", source: "required" });
  });
});

describe("helpers", () => {
  it("follow-up state against today", () => {
    expect(followUpState("2026-12-15", "2026-12-16")).toBe("overdue");
    expect(followUpState("2026-12-16", "2026-12-16")).toBe("soon");
    expect(followUpState("2026-12-23", "2026-12-16")).toBe("soon");
    expect(followUpState("2026-12-24", "2026-12-16")).toBe("later");
    expect(followUpState(null, "2026-12-16")).toBeNull();
  });
  it("open stages and percentages", () => {
    expect(isOpen("proposal")).toBe(true);
    expect(isOpen("won")).toBe(false);
    expect(percent(0.4)).toBe("40%");
    expect(percent(2 / 3)).toBe("66.7%");
    expect(percent(null)).toBeNull();
  });
});
