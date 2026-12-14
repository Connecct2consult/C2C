/** Public website configuration (Phase 2). Content strings live in messages/en.json under "site". */

/** Absolute site origin for SEO (canonical URLs, sitemap, Open Graph). Set NEXT_PUBLIC_SITE_URL when
 *  a real domain exists; until then it is the local address. */
export function siteUrl(): string {
  return (process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3000").replace(/\/$/, "");
}

/** Every public page, in navigation order. Used by the header, footer and sitemap. */
export const SITE_PAGES = [
  "/",
  "/advisory",
  "/ai",
  "/business-solutions",
  "/industries",
  "/pricing",
  "/insights",
  "/about",
  "/contact",
  "/book-consultation",
  "/privacy",
  "/terms",
] as const;
export type SitePath = (typeof SITE_PAGES)[number];

/** Pricing (spec Part 13). Kept here as configuration until the subscription_plans table arrives with
 *  billing (M8), so prices are never hard-coded inside page markup. Amounts in whole US dollars. */
export const PLANS = [
  { key: "platform", monthly: 299, setup: 499, featured: false },
  { key: "foundation", monthly: 699, setup: null, featured: true },
  { key: "enterprise", monthly: null, setup: null, featured: false },
] as const;
export type PlanKey = (typeof PLANS)[number]["key"];

/** Areas a visitor can ask about in the contact and booking forms. Labels are in messages. */
export const ENQUIRY_TOPICS = ["advisory", "ai", "solutions", "pricing", "partnership", "other"] as const;
export type EnquiryTopic = (typeof ENQUIRY_TOPICS)[number];
