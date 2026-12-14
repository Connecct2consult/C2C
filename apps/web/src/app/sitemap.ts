import type { MetadataRoute } from "next";
import { SITE_PAGES, siteUrl } from "@/lib/site/config";

/** Public pages only; the signed-in app (/app) is never listed. */
export default function sitemap(): MetadataRoute.Sitemap {
  const base = siteUrl();
  const priority: Record<string, number> = { "/": 1, "/ai": 0.9, "/advisory": 0.9, "/business-solutions": 0.9, "/pricing": 0.8, "/book-consultation": 0.8 };
  return SITE_PAGES.map((path) => ({
    url: `${base}${path === "/" ? "" : path}`,
    changeFrequency: path === "/privacy" || path === "/terms" ? "yearly" : "monthly",
    priority: priority[path] ?? 0.6,
  }));
}
