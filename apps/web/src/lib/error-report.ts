/**
 * Server error reports to Sentry (SOFT_LAUNCH A8), without the Sentry SDK: one small request per
 * error, through Sentry's public "envelope" endpoint.
 *
 * Client data must not leave in reports, so only the error itself (type, message, stack) and the
 * route that failed are sent: no request headers, cookies, query strings or bodies.
 * Off unless SENTRY_DSN is set (development, tests, the static website).
 */

type Frame = { function?: string; filename: string; lineno?: number; colno?: number; in_app: boolean };

export type ErrorContext = { method: string; path: string; routePath: string; routeType: string };

type Dsn = { endpoint: string; dsn: string };

export function parseDsn(dsn: string | undefined): Dsn | null {
  if (!dsn) return null;
  try {
    const url = new URL(dsn);
    const projectId = url.pathname.replace(/^\/+|\/+$/g, "");
    if (!url.username || !projectId) return null;
    const endpoint = `${url.protocol}//${url.host}/api/${projectId}/envelope/?sentry_key=${url.username}&sentry_version=7`;
    return { endpoint, dsn };
  } catch {
    return null;
  }
}

/** V8 stack lines ("at fn (file:line:col)") to Sentry frames, oldest call first. */
export function parseStack(stack: string | undefined): Frame[] {
  if (!stack) return [];
  const frames: Frame[] = [];
  for (const line of stack.split("\n")) {
    const m = /^\s*at (?:(.+?) \()?(.+?):(\d+):(\d+)\)?$/.exec(line);
    if (!m) continue;
    const filename = m[2];
    frames.push({
      function: m[1],
      filename,
      lineno: Number(m[3]),
      colno: Number(m[4]),
      in_app: !filename.includes("node_modules") && !filename.startsWith("node:"),
    });
  }
  return frames.reverse();
}

export function buildEnvelope(error: unknown, ctx: ErrorContext, dsn: string, environment: string, now = new Date()): string {
  const err = error instanceof Error ? error : new Error(String(error));
  const digest = typeof error === "object" && error !== null && "digest" in error ? String(error.digest) : undefined;
  const eventId = crypto.randomUUID().replace(/-/g, "");
  const frames = parseStack(err.stack);
  const event = {
    event_id: eventId,
    timestamp: now.getTime() / 1000,
    // "node", not "javascript": for browser platforms Sentry fills in the sender's IP address.
    platform: "node",
    level: "error",
    logger: "c2c-web",
    environment,
    transaction: ctx.routePath,
    exception: {
      values: [{ type: err.name || "Error", value: err.message, ...(frames.length > 0 ? { stacktrace: { frames } } : {}) }],
    },
    // Path only: the query string can carry search text or ids typed by a client.
    request: { method: ctx.method, url: ctx.path.split("?")[0] },
    tags: { route_type: ctx.routeType, ...(digest ? { digest } : {}) },
  };
  return [
    JSON.stringify({ event_id: eventId, sent_at: now.toISOString(), dsn }),
    JSON.stringify({ type: "event" }),
    JSON.stringify(event),
  ].join("\n");
}

export async function reportError(error: unknown, ctx: ErrorContext): Promise<void> {
  const target = parseDsn(process.env.SENTRY_DSN);
  if (!target) return;
  try {
    await fetch(target.endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/x-sentry-envelope" },
      body: buildEnvelope(error, ctx, target.dsn, process.env.ENVIRONMENT ?? process.env.NODE_ENV ?? "production"),
      signal: AbortSignal.timeout(5000),
    });
  } catch {
    // Reporting must never break the page that already failed.
  }
}
