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
  it("keeps blueprint prices (spec Part 13)", () => {
    expect(PLANS.map((p) => [p.key, p.monthly, p.setup])).toEqual([
      ["platform", 299, 499],
      ["foundation", 699, null],
      ["enterprise", null, null],
    ]);
    expect(formatPrice(299)).toBe("$299");
  });
  it("lists every required public page (spec Part 3.2)", () => {
    for (const p of ["/", "/about", "/advisory", "/ai", "/business-solutions", "/industries", "/pricing", "/insights", "/contact", "/book-consultation", "/privacy", "/terms"]) {
      expect(SITE_PAGES).toContain(p);
    }
  });
});
