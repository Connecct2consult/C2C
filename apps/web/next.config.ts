import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";
import { calBooking } from "./src/lib/site/booking";
import { securityHeaders } from "./src/lib/security-headers";

// GitHub Pages build (src/lib/site/static-site.ts): plain files only, served under the repository's
// sub-path (NEXT_PUBLIC_BASE_PATH, e.g. /C2C). No server, so no response headers or image optimiser, and
// Cache Components is off: it forbids the "static file" marking that robots.txt, the sitemap and the
// share image need in an export. The public pages read no request data, so they render the same.
const staticSite = process.env.NEXT_PUBLIC_STATIC_SITE === "true";
const staticExport: NextConfig = staticSite
  ? { output: "export", cacheComponents: false, partialPrefetching: false, basePath: process.env.NEXT_PUBLIC_BASE_PATH ?? "", trailingSlash: true, images: { unoptimized: true } }
  : {};

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  poweredByHeader: false,
  experimental: {
    // Dev-only "instant navigation" validation crashes inside Next 16.5.1 itself on every page
    // ("Could not find the module ... instant-validation/boundary.js in the React Client Manifest").
    // Validate only segments that opt in with `export const instant`. Revisit after a Next upgrade.
    instantInsights: { validationLevel: "manual-warning" },
    // A dashboard tab visited in the last 30 seconds opens at once instead of loading again. Saving,
    // approving, logging in or out clears this memory, so a person never sees their own change missing.
    staleTimes: { dynamic: 30 },
  },
  // Dev-only badge: keep it away from the sidebar's account controls (bottom-left).
  devIndicators: { position: "bottom-right" },
  // Container image (Dockerfile): a self-contained server with only the files it needs.
  ...(process.env.NEXT_OUTPUT === "standalone" ? { output: "standalone" as const } : {}),
  ...staticExport,
  // No server on GitHub Pages, so no response headers there (Next warns if this is set).
  headers: staticSite ? undefined : async () => {
    const httpsSite = (process.env.NEXT_PUBLIC_SITE_URL ?? "").startsWith("https://");
    // The booking calendar (CAL_BOOKING_URL) is the only page allowed inside an iframe.
    const cal = calBooking();
    const frameOrigins = cal ? [cal.origin] : [];
    return [{ source: "/:path*", headers: securityHeaders(process.env.NODE_ENV !== "production", httpsSite, frameOrigins) }];
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default createNextIntlPlugin("./src/i18n/request.ts")(nextConfig);
