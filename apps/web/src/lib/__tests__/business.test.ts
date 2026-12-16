import { describe, expect, it } from "vitest";
import en from "../../../messages/en.json";
import { KINDS, PAGE_SIZE, isKind, listQuery, parseRecordForm } from "../business";
import { appBreadcrumbs, orgNav, uiPermissions, visibleNav } from "../navigation";

const form = (data: Record<string, string>) => {
  const f = new FormData();
  for (const [k, v] of Object.entries(data)) f.set(k, v);
  return f;
};
const ID = "0b9f1c3e-7a1d-4c55-9e2b-2f6f0d9a1b23";

describe("parseRecordForm", () => {
  it("trims, leaves out empty fields for new records and clears them on edit", () => {
    expect(parseRecordForm("clients", form({ name: "  Acme ", email: "", status: "active" }), "create")).toEqual({
      payload: { name: "Acme", status: "active" },
      fieldErrors: {},
    });
    expect(parseRecordForm("clients", form({ name: "Acme", email: "", status: "lead" }), "update").payload).toEqual({
      name: "Acme",
      email: null,
      phone: null,
      status: "lead",
      notes: null,
    });
  });
  it("reports problems per field", () => {
    const { fieldErrors } = parseRecordForm(
      "clients",
      form({ name: "A", email: "not-an-email", status: "bogus" }),
      "create",
    );
    expect(fieldErrors).toEqual({ name: "tooShort", email: "email", status: "required" });
  });
  it("needs a project for a deliverable and a due date on or after the start", () => {
    expect(parseRecordForm("deliverables", form({ title: "Pack", status: "not_started" }), "create").fieldErrors).toEqual({
      project_id: "required",
    });
    const p = parseRecordForm(
      "projects",
      form({ name: "Year end", status: "planned", start_date: "2027-02-01", due_date: "2027-01-01" }),
      "create",
    );
    expect(p.fieldErrors).toEqual({ due_date: "dueBeforeStart" });
    expect(parseRecordForm("deliverables", form({ title: "Pack", status: "delivered", project_id: ID }), "create").payload)
      .toEqual({ title: "Pack", status: "delivered", project_id: ID });
  });
});

describe("listQuery", () => {
  it("passes only known filters and valid values", () => {
    const qs = listQuery("requests", { q: " tax ", status: "in_review", priority: "bogus", project_id: "x", page: "3" });
    expect(Object.fromEntries(qs)).toEqual({ limit: String(PAGE_SIZE), q: "tax", status: "in_review", offset: String(2 * PAGE_SIZE) });
    expect(Object.fromEntries(listQuery("projects", { client_id: ID, priority: "high" }))).toEqual({
      limit: String(PAGE_SIZE),
      client_id: ID,
    });
  });
});

describe("record kinds", () => {
  it("only known kinds are accepted", () => {
    expect(isKind("clients")).toBe(true);
    expect(isKind("members")).toBe(false);
    expect(isKind("constructor")).toBe(false);
  });
  it("every field, option and kind has English wording", () => {
    const b = en.business as unknown as {
      kinds: Record<string, Record<string, string>>;
      fields: Record<string, string>;
      options: Record<string, Record<string, string>>;
    };
    for (const [kind, def] of Object.entries(KINDS)) {
      expect(b.kinds[kind]?.title, kind).toBeTruthy();
      for (const f of def.fields) {
        expect(b.fields[f.name], f.name).toBeTruthy();
        for (const o of ("options" in f ? f.options : []) ?? []) expect(b.options[f.name]?.[o], `${f.name}.${o}`).toBeTruthy();
      }
    }
  });
});

describe("business navigation", () => {
  it("record pages are in the menu for every role that can read them", () => {
    const labels = (role: string) => visibleNav(orgNav("o1"), uiPermissions(role)).map((i) => i.label);
    expect(labels("read_only_viewer")).toEqual(expect.arrayContaining(["navClients", "navProjects", "navRequests", "navDeliverables"]));
    expect(labels("nope")).not.toContain("navClients");
    expect(uiPermissions("standard_employee").has("business.delete")).toBe(false);
    expect(uiPermissions("department_manager").has("business.delete")).toBe(true);
  });
  it("trail inside a list: list link, then New or Details", () => {
    expect(appBreadcrumbs("/app/orgs/o1/projects/new", { o1: "Acme" })).toEqual([
      { label: "navHome", href: "/app" },
      { text: "Acme", href: "/app/orgs/o1" },
      { label: "navProjects", href: "/app/orgs/o1/projects" },
      { label: "navNew" },
    ]);
    expect(appBreadcrumbs(`/app/orgs/o1/clients/${ID}`, { o1: "Acme" }).at(-1)).toEqual({ label: "navDetails" });
  });
});
