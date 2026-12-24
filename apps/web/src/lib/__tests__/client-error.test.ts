import { afterEach, describe, expect, it, vi } from "vitest";
import { ReportLimiter, clientErrorSchema, toClientReport } from "../client-error";

const getUser = vi.fn();
vi.mock("@/lib/supabase/server", () => ({ createSupabaseServerClient: async () => ({ auth: { getUser } }) }));

describe("Browser error reports", () => {
  it("sends type, message, stack and the path without its query string", () => {
    const r = toClientReport(new TypeError("x is undefined"), "/app/orgs/1/clients?q=Secret#top", "window");
    expect(r).toMatchObject({ name: "TypeError", message: "x is undefined", path: "/app/orgs/1/clients", source: "window" });
    expect(JSON.stringify(r)).not.toContain("Secret");
    expect(clientErrorSchema.safeParse(r).success).toBe(true);
  });

  it("skips server errors (already reported there) and extension noise", () => {
    expect(toClientReport(Object.assign(new Error("hidden"), { digest: "123" }), "/app", "boundary")).toBeNull();
    expect(toClientReport(new Error("Script error."), "/app", "window")).toBeNull();
    expect(toClientReport("plain text", "/app", "promise")?.message).toBe("plain text");
  });

  it("refuses odd reports", () => {
    const ok = { name: "Error", message: "m", path: "/app", source: "window" };
    expect(clientErrorSchema.safeParse({ ...ok, path: "https://evil.example/" }).success).toBe(false);
    expect(clientErrorSchema.safeParse({ ...ok, source: "other" }).success).toBe(false);
    expect(clientErrorSchema.safeParse({ ...ok, message: "x".repeat(1001) }).success).toBe(false);
  });

  it("limits reports per person and per server", () => {
    const l = new ReportLimiter(2, 3, 60_000);
    expect([l.allow("a", 0), l.allow("a", 1), l.allow("a", 2)]).toEqual([true, true, false]);
    expect([l.allow("b", 3), l.allow("c", 4)]).toEqual([true, false]);
    expect(l.allow("a", 60_002)).toBe(true);
  });
});

describe("/app/client-error route", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
    getUser.mockReset();
  });
  const post = async (body: unknown, headers: Record<string, string> = {}) => {
    const { POST } = await import("../../app/(app)/app/client-error/route");
    return POST(
      new Request("http://localhost/app/client-error", {
        method: "POST",
        headers: { "sec-fetch-site": "same-origin", ...headers },
        body: JSON.stringify(body),
      }),
    );
  };
  const report = { name: "TypeError", message: "boom", path: "/app", source: "window" };

  it("forwards a signed-in person's report to Sentry", async () => {
    vi.stubEnv("SENTRY_DSN", "https://abc123@o1.ingest.us.sentry.io/42");
    const sent = vi.fn<typeof fetch>(async () => new Response(null));
    vi.stubGlobal("fetch", sent);
    getUser.mockResolvedValue({ data: { user: { id: "u-forward" } } });
    expect((await post(report)).status).toBe(204);
    expect(sent).toHaveBeenCalledOnce();
    expect(String(sent.mock.calls[0][1]?.body)).toContain('"route_type":"browser-window"');
  });

  it("refuses other sites, people who are not signed in, and bad reports", async () => {
    vi.stubEnv("SENTRY_DSN", "https://abc123@o1.ingest.us.sentry.io/42");
    const sent = vi.fn(async () => new Response(null));
    vi.stubGlobal("fetch", sent);
    expect((await post(report, { "sec-fetch-site": "cross-site" })).status).toBe(403);
    getUser.mockResolvedValue({ data: { user: null } });
    expect((await post(report)).status).toBe(401);
    getUser.mockResolvedValue({ data: { user: { id: "u-bad" } } });
    expect((await post({ ...report, path: "https://x" })).status).toBe(400);
    expect(sent).not.toHaveBeenCalled();
  });
});
