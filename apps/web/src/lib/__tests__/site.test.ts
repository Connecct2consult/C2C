import { describe, expect, it } from "vitest";
import en from "../../../messages/en.json";
import { ENQUIRY_TOPICS, PLANS, SITE_PAGES } from "../site/config";
import { enquiryFieldErrors, enquirySchema } from "../site/enquiry";
import { formatPrice } from "../site/format";

const valid = {
  kind: "contact",
  name: "Synthetic Visitor",
  email: "visitor@example.com",
  topic: "advisory",
  message: "Please help with our month-end close.",
  consent: "on",
};

describe("enquiry form validation", () => {
  it("accepts a complete contact message", () => {
    expect(enquirySchema.safeParse(valid).success).toBe(true);
  });
  it("turns empty optional fields into undefined", () => {
    const r = enquirySchema.parse({ ...valid, company: "  ", phone: "" });
    expect(r.company).toBeUndefined();
    expect(r.phone).toBeUndefined();
  });
  it("requires a message for contact but not for a booking", () => {
    expect(enquirySchema.safeParse({ ...valid, message: "" }).success).toBe(false);
    expect(enquirySchema.safeParse({ ...valid, kind: "consultation", message: "" }).success).toBe(true);
  });
  it.each([
    ["email", { email: "nope" }],
    ["name", { name: "A" }],
    ["topic", { topic: "crypto" }],
    ["consent", { consent: undefined }],
    ["message", { message: "too short" }],
  ])("reports %s errors with a message code", (field, over) => {
    const r = enquirySchema.safeParse({ ...valid, ...over });
    expect(r.success).toBe(false);
    if (!r.success) {
      const errs = enquiryFieldErrors(r.error);
      expect(Object.keys(errs)).toContain(field);
      // every code must have a translated message
      for (const code of Object.values(errs)) expect(en.site.form.validation).toHaveProperty(code);
    }
  });
});

describe("site configuration", () => {
  it("has a label for every enquiry topic and every plan", () => {
    for (const topic of ENQUIRY_TOPICS) expect(en.site.form.topics).toHaveProperty(topic);
    for (const plan of PLANS) expect(en.site.pricing.plans).toHaveProperty(plan.key);
  });
  it("keeps the agreed AI Back Office OS prices (spec Part 13 + 2026 brochure)", () => {
    expect(PLANS.map((p) => [p.key, p.monthly, p.setup])).toEqual([
      ["platform", 299, 499],
      ["foundation", 699, null],
      ["growth", 1499, null],
      ["scale", 2999, null],
      ["enterprise", null, null],
    ]);
    expect(formatPrice(299)).toBe("$299");
    expect(formatPrice(1499)).toBe("$1,499");
  });
  it("lists every required public page (spec Part 3.2)", () => {
    for (const p of ["/", "/about", "/advisory", "/ai", "/business-solutions", "/industries", "/pricing", "/insights", "/contact", "/book-consultation", "/privacy", "/terms"]) {
      expect(SITE_PAGES).toContain(p);
    }
  });
});

describe("services and pricing catalogue (2026 brochure)", () => {
  const pricing = en.site.pricing;
  const areaKeys = pricing.areas.map((a) => a.key);

  it("lists the six flagship plans in order", () => {
    expect(pricing.flagship.map((p) => [p.name, p.price])).toEqual([
      ["Launch", "$299"],
      ["Build", "$699"],
      ["Grow", "$1,499"],
      ["Scale", "$2,999"],
      ["Operate", "$4,999+"],
      ["Enterprise", "Custom"],
    ]);
  });
  it("gives every listed service a name and a price", () => {
    expect(new Set(areaKeys).size).toBe(areaKeys.length);
    for (const area of pricing.areas) {
      for (const group of area.lists) {
        expect(group.items.length).toBeGreaterThan(0);
        for (const item of group.items) {
          expect(item.name.trim()).not.toBe("");
          expect(item.price.trim()).not.toBe("");
        }
      }
    }
  });
  it("points every 'See prices' link at a real section of the pricing page", () => {
    const anchors = [...en.site.advisory.areas.map((a) => a.anchor), ...en.site.solutions.services.map((s) => s.anchor), "ai"];
    for (const anchor of anchors) expect(areaKeys).toContain(anchor);
  });
});
