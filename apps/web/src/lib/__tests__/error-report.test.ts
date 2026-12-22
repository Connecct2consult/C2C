import { describe, expect, it } from "vitest";
import { buildEnvelope, parseDsn, parseStack } from "../error-report";

const DSN = "https://abc123@o1.ingest.us.sentry.io/42";

describe("Server error reports (Sentry)", () => {
  it("is off without a DSN, and reads the endpoint from one", () => {
    expect(parseDsn(undefined)).toBeNull();
    expect(parseDsn("not a url")).toBeNull();
    expect(parseDsn(DSN)?.endpoint).toBe("https://o1.ingest.us.sentry.io/api/42/envelope/?sentry_key=abc123&sentry_version=7");
  });

  it("sends the error and the route, never the query string, headers or cookies", () => {
    const err = Object.assign(new Error("boom"), { digest: "D1" });
    const body = buildEnvelope(err, { method: "GET", path: "/app/orgs/1/clients?q=Secret+Client", routePath: "/app/orgs/[orgId]/clients", routeType: "render" }, DSN, "staging");
    const [header, item, payload] = body.split("\n").map((l) => JSON.parse(l));
    expect(header.dsn).toBe(DSN);
    expect(item.type).toBe("event");
    expect(payload.exception.values[0]).toMatchObject({ type: "Error", value: "boom" });
    expect(payload.request).toEqual({ method: "GET", url: "/app/orgs/1/clients" });
    expect(payload.tags).toEqual({ route_type: "render", digest: "D1" });
    expect(payload.environment).toBe("staging");
    expect(body).not.toContain("Secret");
    expect(body.toLowerCase()).not.toContain("cookie");
  });

  it("turns a stack into frames, oldest call first", () => {
    const frames = parseStack("Error: x\n    at inner (/app/src/a.ts:3:5)\n    at /app/node_modules/next/b.js:9:1");
    expect(frames).toEqual([
      { function: undefined, filename: "/app/node_modules/next/b.js", lineno: 9, colno: 1, in_app: false },
      { function: "inner", filename: "/app/src/a.ts", lineno: 3, colno: 5, in_app: true },
    ]);
  });
});
