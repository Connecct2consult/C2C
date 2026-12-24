import { MAX_BODY_BYTES, ReportLimiter, clientErrorSchema } from "@/lib/client-error";
import { reportError } from "@/lib/error-report";
import { createSupabaseServerClient } from "@/lib/supabase/server";

const limiter = new ReportLimiter();

/** Browser error reports from the signed-in app (src/lib/client-error.ts), forwarded to Sentry
 *  with the server's key. Answers 204 when accepted: the page that sent it does nothing with it. */
export async function POST(request: Request) {
  const done = new Response(null, { status: 204 });
  // Our own pages only. Browsers set this header themselves.
  const from = request.headers.get("sec-fetch-site");
  if (from && from !== "same-origin") return new Response(null, { status: 403 });
  if (!process.env.SENTRY_DSN) return done;
  if (Number(request.headers.get("content-length") ?? 0) > MAX_BODY_BYTES) return new Response(null, { status: 413 });
  const raw = await request.text();
  if (raw.length > MAX_BODY_BYTES) return new Response(null, { status: 413 });

  const { data } = await (await createSupabaseServerClient()).auth.getUser();
  if (!data.user) return new Response(null, { status: 401 });

  let body: unknown;
  try {
    body = JSON.parse(raw);
  } catch {
    return new Response(null, { status: 400 });
  }
  const parsed = clientErrorSchema.safeParse(body);
  if (!parsed.success) return new Response(null, { status: 400 });
  if (!limiter.allow(data.user.id)) return done;

  const r = parsed.data;
  const error = new Error(r.message);
  error.name = r.name;
  error.stack = r.stack;
  await reportError(error, { method: "GET", path: r.path, routePath: r.path, routeType: `browser-${r.source}` });
  return done;
}
