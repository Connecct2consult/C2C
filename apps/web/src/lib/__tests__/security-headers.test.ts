import { describe, expect, it } from "vitest";
import { securityHeaders } from "../security-headers";

const get = (dev: boolean, key: string) => securityHeaders(dev).find((h) => h.key === key)?.value;

describe("securityHeaders", () => {
  it("forbids framing and plugins in every mode", () => {
    for (const dev of [true, false]) {
      expect(get(dev, "Content-Security-Policy")).toContain("frame-ancestors 'none'");
      expect(get(dev, "Content-Security-Policy")).toContain("object-src 'none'");
      expect(get(dev, "X-Frame-Options")).toBe("DENY");
      expect(get(dev, "Content-Security-Policy")).toContain("frame-src 'none'");
    }
  });
  it("upgrades insecure requests only when the site runs on https", () => {
    const csp = (dev: boolean, https: boolean) =>
      securityHeaders(dev, https).find((h) => h.key === "Content-Security-Policy")?.value;
    expect(csp(false, true)).toContain("upgrade-insecure-requests");
    expect(csp(false, false)).not.toContain("upgrade-insecure-requests"); // e.g. a build tested on localhost
  });
  it("allows eval and websockets only in development", () => {
    expect(get(true, "Content-Security-Policy")).toContain("'unsafe-eval'");
    expect(get(false, "Content-Security-Policy")).not.toContain("'unsafe-eval'");
    expect(get(false, "Content-Security-Policy")).not.toContain("ws:");
  });
  it("sends HSTS only in production", () => {
    expect(get(false, "Strict-Transport-Security")).toMatch(/max-age=\d+/);
    expect(get(true, "Strict-Transport-Security")).toBeUndefined();
  });
});
