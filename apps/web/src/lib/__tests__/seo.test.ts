import { describe, expect, it } from "vitest";
import en from "../../../messages/en.json";
import { faqData, serviceData } from "../../components/site/json-ld";
import { SITE_PAGES } from "../site/config";
import { pageMetadata } from "../site/seo";

// Which message namespace holds each public page's metaTitle / metaDescription.
const NS: Record<(typeof SITE_PAGES)[number], keyof typeof en.site> = {
  "/": "home",
  "/advisory": "advisory",
  "/ai": "ai",
  "/business-solutions": "solutions",
  "/industries": "industries",
  "/pricing": "pricing",
  "/insights": "insights",
  "/about": "about",
  "/contact": "contact",
  "/book-consultation": "book",
  "/privacy": "privacy",
  "/terms": "terms",
};

describe("search metadata for every public page", () => {
  const meta = SITE_PAGES.map((path) => {
    const ns = en.site[NS[path]] as { metaTitle: string; metaDescription: string };
    return { path, title: ns.metaTitle, description: ns.metaDescription };
  });

  it("covers every page in the sitemap", () => {
    expect(Object.keys(NS).sort()).toEqual([...SITE_PAGES].sort());
  });
  it("has a unique title and description per page", () => {
    expect(new Set(meta.map((m) => m.title)).size).toBe(meta.length);
    expect(new Set(meta.map((m) => m.description)).size).toBe(meta.length);
  });
  it("keeps titles and descriptions to lengths search results show in full", () => {
    // Privacy and terms are under legal review (2026-12-17): their text is not changed here.
    for (const m of meta.filter((x) => x.path !== "/privacy" && x.path !== "/terms")) {
      expect(m.title.length, `${m.path} title`).toBeLessThanOrEqual(60);
      expect(m.description.length, `${m.path} description`).toBeGreaterThanOrEqual(70);
      expect(m.description.length, `${m.path} description`).toBeLessThanOrEqual(170);
    }
  });
});

describe("pageMetadata", () => {
  it("gives each page its own canonical link and share card", () => {
    const m = pageMetadata({ path: "/pricing", title: "Pricing", description: "Prices." });
    expect(m.alternates?.canonical).toBe("/pricing");
    expect(m.openGraph).toMatchObject({ url: "/pricing", title: "Pricing · Connect2Consult", description: "Prices." });
    expect(m.twitter).toMatchObject({ title: "Pricing · Connect2Consult" });
  });
  it("can skip the brand suffix (home page)", () => {
    const m = pageMetadata({ path: "/", title: "Connect2Consult — Home", description: "d", absoluteTitle: true });
    expect(m.title).toEqual({ absolute: "Connect2Consult — Home" });
    expect(m.openGraph).toMatchObject({ title: "Connect2Consult — Home" });
  });
});

describe("structured data", () => {
  it("turns visible FAQs into FAQPage data", () => {
    const data = faqData(en.site.pricing.faq);
    expect(data["@type"]).toBe("FAQPage");
    expect((data.mainEntity as unknown[]).length).toBe(en.site.pricing.faq.length);
  });
  it("lists a page's services in its Service data", () => {
    const data = serviceData({ name: "Advisory", description: "d", path: "/advisory", services: ["Bookkeeping"] });
    expect(data["@type"]).toBe("Service");
    expect(JSON.stringify(data)).toContain('"name":"Bookkeeping"');
  });
});
