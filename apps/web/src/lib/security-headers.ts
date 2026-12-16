/**
 * Security headers for every page (spec Part 18).
 *
 * Known gap: script-src allows 'unsafe-inline'. Next.js streams inline RSC scripts and the theme
 * script is inline. A nonce-based policy needs every page rendered per request, and Next.js
 * documents nonces as incompatible with Partial Prerendering / Cache Components, which this app
 * uses (pre-built page shells). Hashes cannot cover the per-request RSC scripts either. Decision
 * and mitigations: DECISION_LOG D-30, SECURITY.md.
 */
/** `httpsSite`: the site is served over https (NEXT_PUBLIC_SITE_URL), so plain-http requests can be
 *  upgraded. Off for local runs, including production builds tested on http://localhost.
 *  `frameOrigins`: origins the pages may embed in an iframe (only the booking calendar, E3-7);
 *  empty means no embedded pages at all. */
export function securityHeaders(dev: boolean, httpsSite = false, frameOrigins: string[] = []): { key: string; value: string }[] {
  const csp = [
    "default-src 'self'",
    `script-src 'self' 'unsafe-inline'${dev ? " 'unsafe-eval'" : ""}`,
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self'",
    `connect-src 'self'${dev ? " ws:" : ""}`,
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
    `frame-src ${frameOrigins.length > 0 ? frameOrigins.join(" ") : "'none'"}`,
    ...(httpsSite ? ["upgrade-insecure-requests"] : []),
  ].join("; ");
  return [
    { key: "Content-Security-Policy", value: csp },
    { key: "X-Content-Type-Options", value: "nosniff" },
    { key: "X-Frame-Options", value: "DENY" },
    { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
    { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=()" },
    { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
    ...(dev ? [] : [{ key: "Strict-Transport-Security", value: "max-age=63072000; includeSubDomains" }]),
  ];
}
