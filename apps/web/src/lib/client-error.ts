/**
 * Browser error reports (SOFT_LAUNCH A8). The browser never talks to Sentry: it posts a short
 * report to our own /app/client-error route, which forwards it with the server's SENTRY_DSN.
 * So the Content-Security-Policy stays connect-src 'self', no key is built into the pages, and
 * Sentry never sees the visitor's IP address.
 *
 * Only the error itself is sent: its type, message, stack and the page path (no query string,
 * no page content, no form values).
 */
import { z } from "zod";

export const CLIENT_ERROR_PATH = "/app/client-error";

export const clientErrorSchema = z.object({
  name: z.string().max(100),
  message: z.string().max(1000),
  stack: z.string().max(8000).optional(),
  path: z.string().max(300).startsWith("/"),
  source: z.enum(["boundary", "window", "promise"]),
});

export type ClientErrorReport = z.infer<typeof clientErrorSchema>;

/** Cap on the request body the route reads, in bytes. */
export const MAX_BODY_BYTES = 12_000;

/** Turns whatever was thrown into a report, or null when it should not be sent:
 *  - errors with a digest came from the server, which has reported them already;
 *  - "Script error." is a cross-origin script (usually a browser extension) with no details. */
export function toClientReport(error: unknown, path: string, source: ClientErrorReport["source"]): ClientErrorReport | null {
  if (typeof error === "object" && error !== null && "digest" in error && error.digest) return null;
  const err = error instanceof Error ? error : new Error(typeof error === "string" ? error : "Non-error value thrown");
  if (!err.message || err.message === "Script error.") return null;
  return {
    name: (err.name || "Error").slice(0, 100),
    message: err.message.slice(0, 1000),
    stack: err.stack?.slice(0, 8000),
    path: (path.split(/[?#]/)[0] || "/").slice(0, 300),
    source,
  };
}

/** A small allowance per person and per server, so a page stuck in an error loop (or someone
 *  posting on purpose) cannot use up the Sentry free plan. */
export class ReportLimiter {
  private hits = new Map<string, number[]>();
  private all: number[] = [];
  constructor(
    private perPerson = 5,
    private perServer = 30,
    private windowMs = 60_000,
  ) {}

  allow(person: string, now = Date.now()): boolean {
    const since = now - this.windowMs;
    this.all = this.all.filter((t) => t > since);
    const mine = (this.hits.get(person) ?? []).filter((t) => t > since);
    if (mine.length >= this.perPerson || this.all.length >= this.perServer) {
      this.hits.set(person, mine);
      return false;
    }
    mine.push(now);
    this.all.push(now);
    this.hits.set(person, mine);
    if (this.hits.size > 1000) {
      for (const [k, v] of this.hits) if (!v.some((t) => t > since)) this.hits.delete(k);
    }
    return true;
  }
}

/** Sends a report from the browser. Fire and forget: reporting must never break the page. */
export function sendClientReport(report: ClientErrorReport | null): void {
  if (!report) return;
  try {
    void fetch(CLIENT_ERROR_PATH, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(report),
      keepalive: true,
    }).catch(() => undefined);
  } catch {
    // ignore
  }
}
