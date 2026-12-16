import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";
import { calBooking } from "./src/lib/site/booking";
import { securityHeaders } from "./src/lib/security-headers";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  poweredByHeader: false,
  experimental: {
    // Dev-only "instant navigation" validation crashes inside Next 16.5.1 itself on every page
    // ("Could not find the module ... instant-validation/boundary.js in the React Client Manifest").
    // Validate only segments that opt in with `export const instant`. Revisit after a Next upgrade.
    instantInsights: { validationLevel: "manual-warning" },
  },
  // Dev-only badge: keep it away from the sidebar's account controls (bottom-left).
  devIndicators: { position: "bottom-right" },
  async headers() {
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
