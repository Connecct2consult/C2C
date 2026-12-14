import type { MetadataRoute } from "next";
import { siteUrl } from "@/lib/site/config";

/** Until launch (Phase 11) nothing is public. When NEXT_PUBLIC_SITE_INDEXABLE is not "true", every
 *  crawler is asked to stay away, so a preview deployment can never be indexed by accident. */
export default function robots(): MetadataRoute.Robots {
  const indexable = process.env.NEXT_PUBLIC_SITE_INDEXABLE === "true";
  return {
    rules: indexable
      ? [{ userAgent: "*", allow: "/", disallow: ["/app", "/invite", "/auth", "/login/mfa"] }]
      : [{ userAgent: "*", disallow: "/" }],
    sitemap: `${siteUrl()}/sitemap.xml`,
  };
}
